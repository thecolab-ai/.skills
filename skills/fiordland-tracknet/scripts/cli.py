#!/usr/bin/env python3
"""Read Tracknet's summer departure tables, including the Kepler shuttles."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.tracknet.net/welcome/summer"
OWNER = "Tracknet Transport"
ZONE = "Pacific/Auckland"
TABLES = {"Te Anau": 7, "Queenstown": 6, "Divide": 4, "Milford Sound": 4,
          "Routeburn Shelter": 2, "Kepler": 5, "Manapouri": 1}
NOTICE = ("Summer timetable only. * On demand only. Bookings essential. "
          "Current operations, seats and connections unconfirmed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def season(page, today):
    content = text(page)
    dates, = re.findall(r"Summer Timetable \(([^()]+)\)", content)
    if f"Great Walks season from {dates}." not in content:
        raise ValueError("Missing or conflicting summer dates")
    start, end = [datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", d), "%d %B %Y").date()
                  for d in dates.split(" to ")]
    if not 0 < (end - start).days < 366 or end < today:
        raise ValueError(f"Expired or invalid summer timetable ({dates})")
    if "Key: * On demand only" not in content or "Bookings are essential" not in content:
        raise ValueError("Changed timetable conditions")
    return start, end


def service(table, label, times):
    origin, destination = table, label
    connection = label.startswith("Connecting bus")
    if connection:
        (destination, origin), = re.findall(r"^Connecting bus to (.+) \(from (.+)\)$", label)
    elif table == "Kepler":
        origin, destination = label.split(" to ")
    if not origin or not destination or origin == destination:
        raise ValueError("Invalid endpoints")
    departures = [part.strip() for part in times.split("|")]
    for item in departures:
        if not re.fullmatch(r"(?:[1-9]|1[0-2]):[0-5]\d(?:am|pm)\s*\*?(?: \(Stopover in [^()]+\))?", item):
            raise ValueError("Changed departure time or marker")
    return {"table": table, "label": label, "from": origin, "to": destination,
            "connection": connection, "departures": departures}


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if (len(tables) != len(TABLES) or page.count("<table") != len(tables)
            or page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page)):
        raise ValueError("Incomplete or paginated timetable")
    start, end = season(page, today)
    rows = []
    for table, source in zip(TABLES, tables):
        header, = re.findall(r"<th\b[^>]*>(.*?)</th>", source, re.S)
        expected = "Kepler Shuttle Services" if table == "Kepler" else table + " To"
        if text(header).rstrip(":") != expected:
            raise ValueError("Unrecognised timetable heading")
        body, = re.findall(r"<tbody>(.*?)</tbody>", source, re.S)
        # Queenstown contains a redundant opening tr. Count actual cells as well.
        records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        if body.count("<td") != len(records) * 3 or body.count("</tr>") != len(records):
            raise ValueError(f"Incomplete {table} table")
        seen = set()
        for row in records:
            cells = [text(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
            # The untimed package promotion has an unclosed cell.
            if table == "Kepler" and text(row) == "Kepler Loop Package Choose your bus and/or ferry connections See Options":
                continue
            label, times, action = cells
            if action != "Book Now" or label in seen:
                raise ValueError("Duplicate or unexpected timetable row")
            seen.add(label)
            rows.append(service(table, label, times))
        if len(seen) != TABLES[table]:
            raise ValueError(f"Changed {table} route count")
    return start, end, rows


def lookup(args):
    chosen = args.table.strip().casefold() if args.table is not None else None
    if chosen is not None and chosen not in {t.casefold() for t in TABLES}:
        raise Invalid("Choose a table from " + ", ".join(TABLES))
    page = nzfetch.fetch_text(URL, timeout=12, allowed_hosts={"www.tracknet.net"})
    today = datetime.now(ZoneInfo(ZONE)).date()
    start, end, rows = parse(page, today)
    selected = [r for r in rows if chosen is None or r["table"].casefold() == chosen]
    meta = provenance(URL, OWNER, licence="All rights reserved", latest_data=f"{start}/{end}")
    meta.update(timezone=ZONE, season_start=start.isoformat(), season_end=end.isoformat(),
                future_season=start > today, total=len(rows), returned=len(selected),
                paging_complete=True, warning=NOTICE)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--table", help="select one printed table: " + ", ".join(TABLES))
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        message = ("network error: " if code in (4, 5) else "Timetable unknown. ") + str(exc)
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        prefix = "Future season" if meta["future_season"] else "Season"
        print(f"{prefix} {meta['season_start']} to {meta['season_end']} | {ZONE}")
        print(f"{meta['returned']} of {meta['total']} timetable rows | {NOTICE}")
        for r in data["results"]:
            route = r["label"] if r["connection"] else f"{r['from']} to {r['to']}"
            print(f"{r['table']} | {route} | " + " | ".join(r["departures"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
