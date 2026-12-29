#!/usr/bin/env python3
"""Read Wilsons Abel Tasman sailing tables."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


URL = "https://www.abeltasman.co.nz/sailing-timetables/"
OWNER = "Wilsons Abel Tasman"
SEASONS = ("high", "shoulder", "low")
CLOCK = r"(?:[01]?\d|2[0-3])"
CELL = re.compile(rf"(?:No stop|{CLOCK}:[0-5]\d(\*\*?| \(o/[dr]\)| \(drop off only\))?)")


def table_rows(direction, table, notes):
    headers = [clean(x) for x in re.findall(r'<th scope="col">(.*?)</th>', table, re.S)]
    services = headers[1:-1]
    kind = "Departure" if direction == "Northbound" else "Return"
    if (not services or headers[0] != "Destination" or headers[-1] != "Fare"
            or len(set(services)) != len(services)
            or not all(re.match(rf"{CLOCK}\.[0-5]\d {kind}\b", h) for h in services)):
        raise ValueError(f"{direction} service headings changed")
    records = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (len(records) != table.count("<tr") or len(records) != table.count("</tr>")
            or sum(tr.count("<td") for tr in records[1:]) != table.count("<td")):
        raise ValueError("Unexpected timetable layout")
    rows, stops, skipped = [], [], []
    for number, tr in enumerate(records[1:], 1):
        names = re.findall(r'<th scope="row">(.*?)</th>', tr, re.S)
        stop = clean(names[0]) if len(names) == 1 else ""
        stops.append(stop)
        cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", tr, re.S)]
        reason = None
        if not stop or len(cells) != len(services) + 1 or tr.count("<td") != len(cells):
            reason = "Incomplete stop or service column"
        elif not (cells[-1] == "—" and stop == "Kaiteretere" or re.fullmatch(r"NZ\$\d+(?:\.\d{2})?", cells[-1])):
            reason = "Unknown fare"
        else:
            for service, value in zip(services, cells):
                match = CELL.fullmatch(value)
                if not match:
                    reason = f"Unknown sailing entry for {service}"
                    break
                marker = (match[1] or "").strip(" ()")
                if marker and marker != "drop off only" and not any(n.startswith(marker + " ") for n in notes):
                    raise ValueError(f"Missing explanation for {marker}")
        if reason:
            skipped.append(dict(direction=direction, row=number, stop=stop or f"Row {number}", reason=reason))
            continue
        fare = cells[-1]
        rows.append(dict(direction=direction, stop=stop, one_way_nzd=None if fare == "—" else fare[3:],
                         sailings=[dict(service=h, time_as_listed=v) for h, v in zip(services, cells)]))
    if not rows:
        raise ValueError(f"No verifiable {direction} stops")
    return stops, rows, skipped


def parse(page, season, stop):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    parts = re.split(r'<div class="wa-jp-timetable" data-season="([^"]+)">', page)
    if (parts[1::2] != list(SEASONS) or "</html>" not in page
            or re.search(r"""<a\b[^>]*\shref\s*=\s*["']?(?:[^"'<>\s]*(?:[?&]|&amp;)paged?=\d+"""
                         r"""|(?:[^"'<>\s]*/)?page/\d+\b)|>\s*(?:Load more|Next page)\s*<""", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)""", page, re.I)
            or "one-way fares for each season" not in page):
        raise ValueError("Missing or incomplete seasonal timetable")
    panel = dict(zip(parts[1::2], parts[2::2]))[season]
    label = re.search(r'<p class="wa-jp-timetable__date-label">(.*?)</p>', panel, re.S)
    section = re.search(r'<div class="wa-jp-timetable__notes">(.*?)</div>', panel, re.S)
    if not label or not clean(label[1]) or re.search(r"\d{4}", clean(label[1])) or not section:
        raise ValueError("Season dates or notes changed")
    notes = [clean(n) for n in re.findall(r"<li\b[^>]*>(.*?)</li>", section[1], re.S | re.I)]
    if len(notes) != len(re.findall(r"<li\b", section[1], re.I)) or len(notes) != section[1].lower().count("</li>"):
        raise ValueError("Incomplete seasonal notes")
    if not all(notes) or not any("One-way fares" in n for n in notes) or (season == "high"
            and not any("Christmas" in n for n in notes)):
        raise ValueError("Missing fare or holiday exceptions")
    directions = re.split(r'<h3 class="wa-jp-timetable__direction-heading">([^<]+)</h3>', panel)
    if directions[1::2] != ["Northbound", "Southbound"]:
        raise ValueError("Directions changed")
    groups = []
    for direction, block in zip(directions[1::2], directions[2::2]):
        tables = re.findall(r'<table class="wa-jp-timetable__table">(.*?)</table>', block, re.S)
        if len(tables) != 1:
            raise ValueError("Missing or extra sailing table")
        groups.append(table_rows(direction, tables[0], notes))
    (outbound, north, bad_north), (inbound, south, bad_south) = groups
    # Compare the complete route, including labels from rows with bad cells.
    if len(outbound) != len(inbound):
        raise ValueError("Unequal stop counts")
    stops = []
    for a, b in zip(outbound, reversed(inbound)):
        if not (a or b) or (a and b and a != b):
            raise ValueError("Inconsistent stop names between directions")
        stops.append(a or b)
    if stops[0] != "Kaiteretere" or stops[-1] != "Tōtaranui" or len(stops) != len(set(stops)):
        raise ValueError("Stops incomplete or inconsistent between directions")
    rows = north + south
    skipped = bad_north + bad_south
    term = plain(stop)
    if term == "kaiteriteri":
        term = "kaiteretere"
    matches = [r for r in rows if term in plain(r["stop"])]
    warning = "Year, update date and live operation unknown. Read seasonal notes with each sailing."
    if skipped:
        labels = ", ".join(f"{r['direction']} {r['stop']} ({r['reason']})" for r in skipped)
        warning += f" Skipped {len(skipped)} rows: {labels}."
    if not matches:
        if skipped:
            raise ValueError("No verified match in partial timetable. " + warning)
        raise InputError("No matching Wilsons stop in this season")
    fares = {r["stop"]: r["one_way_nzd"] for r in south}
    differences = [r["stop"] for r in north if r["stop"] in fares and fares[r["stop"]] != r["one_way_nzd"]]
    if differences:
        warning += " Listed fares differ by direction at " + ", ".join(differences) + "."
    meta = provenance(URL, OWNER, licence="© Wilsons Abel Tasman. All rights reserved.",
                      latest_data=clean(label[1]))
    meta.update(total=len(rows) + len(skipped), partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                returned=len(matches), paging_complete=True, season=season,
                timezone="Pacific/Auckland", notes=notes, warning=warning)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("season", choices=SEASONS)
    parser.add_argument("--stop")
    parser.add_argument("--json", action="store_true")
    url, owner = URL, OWNER
    try:
        args = parser.parse_args(argv)
        if args.stop is not None and not plain(args.stop):
            raise InputError("Supply a stop name")
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.abeltasman.co.nz"},
                                             timeout=12, max_bytes=500000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = body.decode("utf-8")
        data = parse(page, args.season, (args.stop or "").strip())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify sailings: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Period", meta["latest_data"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        for row in data["results"]:
            fare = row["one_way_nzd"]
            print(row["direction"], row["stop"], "NZ$" + fare if fare else "—")
            for sailing in row["sailings"]:
                print(" ", sailing["service"], "|", sailing["time_as_listed"])
        print(*meta["notes"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
