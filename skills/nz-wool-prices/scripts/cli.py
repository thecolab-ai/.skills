#!/usr/bin/env python3
"""Read national auction prices from Wools of New Zealand's published workbook."""
import argparse
from collections import Counter
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Wools of New Zealand"
PAGE = "https://woolsnz.com/growers"
BOOK = "https://docs.google.com/spreadsheets/d/e/2PACX-1vS5aTsW-r-bPu1IPHlY8yRiGBx0raxXhZ-vuk0YcZV7Qdov0QApOGuYyUG51bhzrmslYmRUQeI3DtAB/pubhtml"
ZONE = "Pacific/Auckland"
COLUMNS = ["Section", "Micron range", "Type", "Grade / length", "Price (c/kg)", "Previous sale (c/kg)", "Change"]
SECTIONS = {"Merino": 6, "Mid Micron": 7, "Crossbred Fleece": 3, "Crossbred 2nd Shear": 3,
            "XBD Lambs": 4, "Oddments": 2}
NOTE = ("Prices tab has no separate date. Sale dates come from the same workbook and may update "
        "separately. Blank and NA prices are unknown.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(tab):
    url = f"{BOOK}/sheet?headers=false&gid={tab}"
    page = nzfetch.fetch_text(url, allowed_hosts={"docs.google.com"}, max_bytes=500_000, timeout=15)
    bodies = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
    if (len(bodies) != 1 or not page.strip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""rel=['"]next['"]""", page, re.I)):
        raise ValueError("Missing, paged or incomplete published sheet")
    body = bodies[0]
    rows = []
    parts = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not parts or len(parts) != body.count("<tr") or len(parts) != body.count("</tr>"):
        raise ValueError("Incomplete sheet rows")
    for row in parts:
        if 'class="freezebar-cell ' in row and not re.sub("<[^>]+>", "", row).strip():
            continue
        if not row.startswith(f'<th id="{tab}R{len(rows)}"'):
            raise ValueError("Missing or repeated sheet row")
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != (7 if tab == 1 else 3) or len(cells) != row.count("<td"):
            raise ValueError("Unexpected sheet columns")
        rows.append([unescape(re.sub("<[^>]+>", "", cell)).strip() for cell in cells])
    if not rows:
        raise ValueError("Empty sheet")
    return rows


def cents(value):
    if not re.fullmatch(r"[1-9][0-9]{0,4}", value):
        raise ValueError("Invalid cents per kg")
    return int(value)


def season(details, history, today):
    if (details[2:3] != [["Field", "This sale", "Notes"]]
            or history[2:3] != [["Sale code", "Sale date", "SWI (c/kg)"]]):
        raise ValueError("Sale headings changed")
    fields = {k: v for k, v, _ in details[3:]}
    if len(fields) != len(details) - 3 or not re.fullmatch(r"20\d\d/\d\d", fields["Season"]):
        raise ValueError("Invalid sale details")
    year = int(fields["Season"][:4])
    if fields["Season"] != f"{year}/{(year+1) % 100:02d}":
        raise ValueError("Unexpected season")
    rows = []
    seen = set()
    for code, stamp, price in history[3:]:
        if not (code or stamp or price):
            continue
        day = date.fromisoformat(stamp)
        if (not re.fullmatch(r"[A-Z]+[0-9]+", code) or code in seen
                or not date(year, 7, 1) <= day < date(year+1, 7, 1)
                or (rows and stamp <= rows[-1]["date"])):
            raise ValueError("Unexpected season sale or order")
        seen.add(code)
        rows.append(dict(sale=code, date=stamp, swi_c_per_kg=cents(price)))
    if len(rows) < 2:
        raise ValueError("Comparison sale unavailable")
    for row, label, key in [(rows[-1], "Sale code", "Sale date"), (rows[-2], "Compared to sale", "Compared sale date")]:
        day = date.fromisoformat(row["date"])
        if fields[label] != row["sale"] or fields[key] != day.strftime("%A, %d %b %Y").replace(", 0", ", "):
            raise ValueError("Sale and season tabs disagree")
    if rows[-1]["swi_c_per_kg"] != cents(fields["SWI (c/kg)"]):
        raise ValueError("Indicator and season tabs disagree")
    if not 0 <= (today - date.fromisoformat(rows[-1]["date"])).days <= 42:
        raise ValueError("Latest sale is in the future or more than 42 days old")
    return fields["Season"], rows


def prices(sheet):
    if sheet[0] != COLUMNS or Counter(row[0] for row in sheet[1:]) != SECTIONS:
        raise ValueError("Price columns or grade coverage changed")
    rows = []
    seen = set()
    for section, micron, kind, grade, current, previous, change in sheet[1:]:
        key = section, micron, kind, grade
        if not kind or key in seen or (section.startswith("Crossbred") and not (grade and micron)):
            raise ValueError("Incomplete or repeated wool type")
        seen.add(key)
        now, before = [None if cell in ("", "NA") else cents(cell) for cell in (current, previous)]
        if change not in ("", "NA") and (not now or not before or int(change) != now - before):
            raise ValueError("Inconsistent published price change")
        rows.append(dict(section=section, micron_range=micron or None, type=kind, grade_or_length=grade or None,
                         price_c_per_kg=now, previous_c_per_kg=before))
    if not any(r["price_c_per_kg"] for r in rows):
        raise ValueError("No current prices published")
    return rows


def lookup(args, meta):
    if args.query is not None and (not args.query.strip() or args.command != "prices"):
        raise InputError("Use a nonblank --query with prices only")
    details = table(0)
    sheet = table(1) if args.command == "prices" else None
    label, history = season(details, table(2), datetime.now(ZoneInfo(ZONE)).date())
    meta.update(latest_data=history[-1]["date"], time_zone=ZONE, season=label, latest=history[-1],
                previous=history[-2], workbook=BOOK, swi_unit="NZ cents/kg clean, NZD COF", paging_complete=True)
    if sheet is None:
        records = rows = history
    else:
        meta.update(price_unit="NZ cents/kg, NZD COF", note=NOTE)
        records = prices(sheet)
        terms = (args.query or "").casefold().replace("–", "-").split()
        rows = []
        for row in records:
            text = " ".join(row[k] or "" for k in ("section", "micron_range", "type", "grade_or_length"))
            if all(word in text.casefold().replace("–", "-") for word in terms):
                rows.append(row)
        if not rows:
            raise InputError("No matching wool grade in the published price table")
    meta.update(total=len(rows), before_filter=len(records))
    return result_envelope(rows, meta)


def display(result):
    meta = result["meta"]
    print(f"{OWNER} | {PAGE} | retrieved {meta['retrieved_at']}")
    print(f"{meta['season']} | {meta['time_zone']} | {meta['total']} of {meta['before_filter']} rows")
    print("Strong Wool Indicator |", meta["swi_unit"])
    if "note" in meta:
        print(f"Current then previous | {meta['price_unit']} | {meta['note']}")
        for key in ("latest", "previous"):
            sale = meta[key]
            print(sale["sale"], sale["date"], "SWI", sale["swi_c_per_kg"])
    for row in result["results"]:
        print(" | ".join("unknown" if x is None else str(x) for x in row.values()))


def main(argv):
    meta = provenance(PAGE, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["prices", "season"])
    parser.add_argument("--query", help="all words in a grade description")
    parser.add_argument("--json", action="store_true")
    try:
        result = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        result = error_envelope(3, "Missing New Zealand time zone data", meta)
    except nzfetch.FetchError as exc:
        result = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                                retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        result = error_envelope(6, f"Invalid wool sale data: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        display(result)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
