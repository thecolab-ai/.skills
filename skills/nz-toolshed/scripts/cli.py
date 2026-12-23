#!/usr/bin/env python3
"""Read The ToolShed NZ holiday schedule and its store exceptions."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.thetoolshed.co.nz/page/12/the-toolshed-store-locations"
RIGHTS = "© The ToolShed. Personal use only. No public or commercial use."
ZONE = "Pacific/Auckland"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def closed_stores(cell):
    red = r'<span style="color: #ff0000;">([^<>]+)</span>'
    names = [name.strip() for part in re.findall(red, cell)
             for name in clean(part).strip(",").split(",")]
    # Never discard an unfamiliar way of marking a store as closed.
    rest = re.sub(red, "", cell)
    rest = re.sub(r'<span style="font-size: \d+px;">|</?strong>|<br />|</span>', "", rest)
    if "<" in rest or not all(names):
        raise ValueError("unrecognised store highlighting")
    return names


def parse(page, today):
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if "</html>" not in page or len(tables) != 1:
        raise ValueError("expected one complete holiday table")
    table = tables[0]
    sections = []
    rows = []
    pieces = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(pieces) != table.count("<tr") or len(pieces) != table.count("</tr>"):
        raise ValueError("incomplete holiday rows")
    for piece in pieces:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", piece, re.S)
        if len(cells) != piece.count("<td") or len(cells) != piece.count("</td>"):
            raise ValueError("incomplete columns")
        if len(cells) == 1:
            heading = re.fullmatch(r"\s*<h3[^>]*>(National Holidays|Provincial Anniversaries) (\d{4})</h3>(.*)",
                                   cells[0], re.S)
            if not heading or (sections and len(rows) == sections[-1]):
                raise ValueError("unknown or empty schedule section")
            sections.append(len(rows))
            section, year, note = heading.groups()
            note = clean(note)
            provincial = section == "Provincial Anniversaries"
            if not note or (provincial and "marked in red are CLOSED" not in note):
                raise ValueError("missing or changed store exceptions")
            continue
        if not sections or len(cells) != 3:
            raise ValueError("unexpected holiday columns")
        label, printed, hours = map(clean, cells)
        if not label or (not hours and not label.endswith("(No Stores)")):
            raise ValueError("empty holiday or trading hours")
        date_text = re.sub(r"(?<=\d)(st|nd|rd|th) ", " ", printed)
        day = datetime.strptime(date_text + " " + year, "%A, %d %B %Y").date()
        conflict = day.strftime("%A") != printed.split(",")[0]
        rows.append(dict(section=section, year=int(year), label=label, printed_date=printed,
                         date=None if conflict else day.isoformat(), hours=hours or None,
                         closed_in_red=closed_stores(cells[0]) if provincial else [],
                         notice=note, warning="Weekday and date disagree. Confirm with store." if conflict else None))
    if not rows or sections[-1] == len(rows) or len({(r["label"], r["year"]) for r in rows}) != len(rows):
        raise ValueError("empty or duplicated schedule")
    if not any(r["date"] and r["date"] >= today for r in rows):
        raise ValueError("schedule has no verifiable current or future dates")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of holiday or store label")
    parser.add_argument("--year", type=int)
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "The ToolShed", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        term = normal(args.query.strip()) if args.query is not None else ""
        if args.query is not None and not term:
            raise InputError("enter part of a holiday or store label")
        page = nzfetch.fetch_text(URL, allowed_hosts=["www.thetoolshed.co.nz"], timeout=10, max_bytes=2_000_000)
        today = datetime.now(ZoneInfo(ZONE)).date().isoformat()
        rows = parse(page, today)
        matches = [r for r in rows if term in normal(r["label"]) and
                   (args.year is None or r["year"] == args.year)]
        if not matches:
            raise InputError("No matching published row. Other dates or hours unknown.")
        info = dict(meta(), total=len(rows), returned=len(matches), paging_complete=True,
                    updated_at=None, time_zone=ZONE, local_today=today,
                    note="Published rows only. Named exceptions override general hours. Regular hours unknown.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify holiday schedule ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(RIGHTS)
        print(f"{info['returned']} of {info['total']} rows, {ZONE}. {info['note']}")
        for row in data["results"]:
            print(row["label"], "•", row["printed_date"], row["year"], "•", row["hours"] or "No hours listed")
            if row["closed_in_red"]:
                print("  CLOSED:", ", ".join(row["closed_in_red"]))
            if row["warning"]:
                print("  WARNING:", row["warning"])
            print(" ", row["notice"])
        print(f"{URL} retrieved {info['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
