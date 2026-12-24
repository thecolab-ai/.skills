#!/usr/bin/env python3
"""Read Originair's indicative weekday timetable by direction."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Originair"
HOST = "originair.co.nz"
URL = f"https://{HOST}/flight-info/flight-schedule/"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PAIRS = (("Nelson", "Palmerston North"), ("Nelson", "Wellington"), ("Wellington", "Westport"),
         ("Blenheim", "Christchurch"), ("Blenheim", "Palmerston North"), ("Christchurch", "Nelson"),
         ("Blenheim", "Wellington"))
CITIES = sorted({city for pair in PAIRS for city in pair})
TIME = r"(?:0?[1-9]|1[0-2])[:.][0-5]\d ?(?:am|pm)"
WARNING = ("No general effective date. Date-specific operation unknown. Westport start year unknown. "
           "The Blenheim–Wellington season has approximate boundaries and may have ended.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table_rows(route, table, today):
    origin, destination = route
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or table.count("<td") != table.count("</td>"):
        raise ValueError("Incomplete direction table")
    headers = [clean(x) for x in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", rows.pop(0), re.S)]
    if headers != ["Day", "Time"]:
        raise ValueError("Changed timetable columns")
    period = None
    expired = False
    seasonal = set(route) == {"Blenheim", "Wellington"}
    if seasonal:
        limit = rows.pop(0)
        period = clean(limit)
        match = re.fullmatch(r"This sector will operate from mid December (\d{4}) to mid January (\d{4})", period)
        if 'colspan="2"' not in limit or not match or int(match[2]) != int(match[1]) + 1:
            raise ValueError("Missing or changed seasonal limit")
        expired = today >= datetime(int(match[2]), 2, 1).date()
    if not rows:
        raise ValueError("No weekday rows in direction")
    results = []
    used = set()
    for row in rows:
        days, value = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        labels = re.split(r", | & ", days)
        if (row.count("<td") != 2 or not all(d in DAYS for d in labels)
                or len(set(labels)) != len(labels) or used.intersection(labels)):
            raise ValueError("Unexpected or duplicate day")
        used.update(labels)
        if "Westport" in route:
            limit = re.fullmatch(r"(FROM \d{1,2} [A-Za-z]+) (.+)", value)
            if not limit:
                raise ValueError("Missing or changed Westport qualifier")
            period, value = limit.groups()
            datetime.strptime(period + " 2000", "FROM %d %B %Y")
        times = re.findall(TIME, value, re.I)
        expected = 2 if seasonal and len(labels) > 1 else 1
        if len(times) != expected or " ".join(times) != value or len(set(times)) != len(times):
            raise ValueError("Unexpected time or missing day condition")
        results.append(dict(origin=origin, destination=destination, day_label=days, days=labels,
                            times=times, period=period, season_warning="Past season" if expired else None))
    return results


def parse(page, today):
    if ("<title>Flight Schedule - Originair</title>" not in page or "</html>" not in page
            or "\ufffd" in page):
        raise ValueError("Unexpected schedule page")
    empty_page.no_next_page(page)
    guide, = [clean(p) for p in re.findall(r"<p>(.*?)</p>", page, re.S) if "guide only" in p and "holiday" in p]
    tables = re.findall(r"<h6>([^<]+ - [^<]+)</h6>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(tables) != page.count("<table") or len(tables) != len(PAIRS) * 2:
        raise ValueError("Missing or extra timetable")
    pending = set(PAIRS) | {pair[::-1] for pair in PAIRS}
    rows = []
    for heading, table in tables:
        route = tuple(clean(heading).split(" - "))
        if route not in pending:
            raise ValueError("Changed or duplicate route")
        pending.remove(route)
        rows.extend(table_rows(route, table, today))
    return rows, guide


def lookup(args):
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True)
    rows, guide = parse(page, datetime.now(NZ).date())
    matches = [r for r in rows if (not args.origin or args.origin == r["origin"])
               and (not args.destination or args.destination == r["destination"])
               and (not args.day or args.day in r["days"])]
    if not matches:
        raise Invalid("No matching timetable row. Service unknown")
    meta = provenance(URL, OWNER, licence="© Originair, All Rights Reserved.")
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, timezone="Pacific/Auckland",
                directions=len(PAIRS)*2, guide=guide, warning=WARNING)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--from", dest="origin", choices=CITIES, type=str.title)
    parser.add_argument("--to", dest="destination", choices=CITIES, type=str.title)
    parser.add_argument("--day", choices=DAYS, type=str.title)
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Timetable unknown. {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "day rows |", meta["directions"],
              "directions | page complete | Pacific/Auckland")
        print(meta["guide"], meta["warning"])
        for row in data["results"]:
            print(row["origin"], "to", row["destination"], "|", row["day_label"], "|", " / ".join(row["times"]),
                  "|", row["period"] or "period unknown", row["season_warning"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
