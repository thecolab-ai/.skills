#!/usr/bin/env python3
"""Read SeaLink's North Stradbroke Island ferry timetable."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "SeaLink North Stradbroke Island"
URL = "https://www.sealink.com.au/north-stradbroke-island/ferry-information/timetable/"
VEHICLE = "Vehicle Ferry Base Timetable"
PASSENGER = "Passenger Ferry Timetable"
HOLIDAY = "Passenger Ferry Timetable - Christmas Day"
VESSELS = {"M": "Minjerribah", "SB": "Sea Breeze"}
RESTRICTIONS = {PASSENGER: "Friday, Saturday and Sunday only",
                HOLIDAY: "Does not have a connecting bus service at Dunwich"}
WARNING = ("Queensland departures in AEST (UTC+10). Timetable date, holiday year and current "
           "applicability unknown. Services can be added or removed. Availability unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def departures(title, section):
    table, = re.findall(r"<table>(.*?)</table>", section, re.S)
    if section.count("<table") != 1 or section.count("</table>") != 1:
        raise ValueError("Incomplete departure table")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    expected = {VEHICLE: 10, PASSENGER: 14, HOLIDAY: 12}
    if len(rows) != expected[title]+1 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Changed number of departures")
    headers = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if headers != ["Departs Cleveland", "Departs Dunwich"]:
        raise ValueError("Changed departure headings")
    notes = clean(section.replace(table, ""))
    if title == VEHICLE:
        if ("base timetable only" not in notes or "remove services" not in notes
                or any(f"({k}) = {v}" not in notes for k, v in VESSELS.items())):
            raise ValueError("Vehicle timetable key changed")
    else:
        marked = [clean(s) for s in re.findall(r"<em>(.*?)</em>", section, re.S) if "*" in s]
        if marked != ["*" + RESTRICTIONS[title]] or notes.count("*") != 1:
            raise ValueError("Passenger restriction changed")
    last = {}
    out = []
    for row in rows[1:]:
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 2 or row.count("<td") != 2:
            raise ValueError("Missing departure cell")
        for port, value in zip(("Cleveland", "Dunwich"), cells):
            suffix = r" \((M|SB)\)" if title == VEHICLE else r"\s*(\*)?"
            m = re.fullmatch(r"(1[012]|[1-9])[:.]([0-5]\d)([ap]m)" + suffix, value)
            if not m:
                raise ValueError("Missing or invalid departure time")
            hour = int(m[1]) % 12 + (12 if m[3] == "pm" else 0)
            clock = f"{hour:02}:{m[2]}"
            if clock <= last.get(port, ""):
                raise ValueError("Out-of-order departures")
            last[port] = clock
            out.append(dict(timetable=title, departs=port, time_aest=clock, printed=value,
                            vessel=VESSELS.get(m[4]), restriction=RESTRICTIONS[title] if m[4] == "*" else None))
    if title != VEHICLE and not any(r["restriction"] for r in out):
        raise ValueError("Missing passenger restriction marker")
    return out


def revision(page):
    stamps = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        doc = json.loads(raw)
        graph = doc.get("@graph", []) if isinstance(doc, dict) else []
        if not isinstance(graph, list):
            raise ValueError("Invalid metadata graph")
        for item in graph:
            if isinstance(item, dict) and item.get("@type") == "WebPage" and item.get("url") == URL:
                stamps.append(item.get("dateModified"))
    if len(stamps) != 1 or not isinstance(stamps[0], str):
        raise ValueError("Missing or ambiguous page revision")
    changed = datetime.fromisoformat(stamps[0])
    if changed.utcoffset() is None or changed > datetime.now(timezone.utc):
        raise ValueError("Invalid page revision date or offset")
    return stamps[0]


def parse(page, mode):
    if ("</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next""", page, re.I)
            or page.count(f"<span>{VEHICLE}</span>") != 1):
        raise ValueError("Missing or incomplete timetable page")
    before, body = page.split(f"<span>{VEHICLE}</span>")
    body, tail = body.split(">FAQs</h2>")
    if "<table" in before or "Departs Cleveland" in tail:
        raise ValueError("Unexpected additional timetable")
    parts = re.split(r"<span>([^<>]+)</span>", body)
    titles = [VEHICLE, *parts[1::2]]
    if titles not in ([VEHICLE, PASSENGER], [VEHICLE, PASSENGER, HOLIDAY]):
        raise ValueError("Unknown or missing timetable section")
    if HOLIDAY in titles and ("applies to Christmas Day only" not in body
                              or "Vehicle ferries will operate as normal on Christmas Day" not in body):
        raise ValueError("Changed Christmas service notice")
    rows = []
    for title, section in zip(titles, parts[::2]):
        group = departures(title, section)
        if (title == VEHICLE) == (mode == "vehicle"):
            rows.extend(group)
    return rows, HOLIDAY in titles


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=["vehicle", "passenger"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.sealink.com.au"}, timeout=14, max_bytes=500_000)
        modified = revision(page)
        rows, holiday = parse(page, args.mode)
    except (ValueError, RecursionError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify SeaLink timetable: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        meta = provenance(URL, OWNER, latest_data=modified)
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, zone="Australia/Brisbane",
                    table=args.mode, page_date=modified, christmas_table_present=holiday, warning=WARNING)
        payload = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | page revised {modified} | retrieved {meta['retrieved_at']}")
        print(f"All {len(rows)} departures. {WARNING}")
        print("Christmas Day passenger table present." if holiday else "Christmas Day timetable unknown.")
        previous = None
        for row in rows:
            if row["timetable"] != previous:
                previous = row["timetable"]
                print(previous)
            print(row["departs"], row["time_aest"], row["vessel"] or row["restriction"] or "")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
