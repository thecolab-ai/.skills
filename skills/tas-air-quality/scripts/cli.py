#!/usr/bin/env python3
"""Read the EPA Tasmania current air quality table."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = ("https://epa.tas.gov.au/environment/air/monitoring-air-pollution/monitoring-data/"
       "real-time-air-quality-data-for-tasmania/all-sites-table")
AEST = timezone(timedelta(hours=10))
LICENCE = "CC BY-SA 4.0"
NOTICE = "Indicative only. EPA Tasmania readings and categories reformatted with UTC offsets."
COLUMNS = ["Station", "Date", "TimeAEST", "CurrentPM10", "CurrentPM2.5", "Hour-averagePM2.5", "Category"]


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_time(value):
    return datetime.strptime(value, "%d %B %Y %H:%M").replace(tzinfo=AEST)


def clean(cell):
    return html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()


def parse_table(page, now):
    stamps = re.findall(r"Table created at ([^<]+?) Australian Eastern Standard Time", page)
    tables = re.findall(r'<table class="air-quality-table">(.*?)</table>', page, re.S)
    if len(stamps) != 1 or len(tables) != 1:
        raise ValueError("Missing or repeated table or timestamp")
    issued = parse_time(stamps[0])
    if not timedelta() <= now - issued <= timedelta(hours=1):
        raise ValueError(f"Stale or future table {issued.isoformat()}")
    table = re.sub(r"<!--.*?-->", "", tables[0], flags=re.S)
    if [clean(c) for c in re.findall(r"<th>(.*?)</th>", table, re.S)] != COLUMNS:
        raise ValueError("Changed station columns")
    body = re.search(r"<tbody>(.*?)</tbody>", table, re.S)
    if not body:
        raise ValueError("Missing table body")
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", body[1], re.S)
    if not records or len(records) + 1 != table.count("<tr"):
        raise ValueError("Empty or incomplete air table")
    rows = []
    seen = set()
    for record in records:
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td\s*>", record, re.S)]
        if len(cells) < 2 or not cells[0] or cells[0].casefold() in seen:
            raise ValueError("Missing or duplicate station")
        seen.add(cells[0].casefold())
        row = dict(station=cells[0], observed_at=None, pm10_ug_m3=None, pm2_5_ug_m3=None,
                   pm2_5_hour_ug_m3=None, category=None, unavailable_reason=None)
        if "no data" in [v.casefold() for v in cells[1:]]:
            row["unavailable_reason"] = "No data"
        elif len(cells) != 7 or not cells[6] or not all(re.fullmatch(r"-?\d{1,6}", x) for x in cells[3:6]):
            raise ValueError(f"Invalid observation at {cells[0]}")
        else:
            stamp = parse_time(cells[1] + " " + cells[2])
            if stamp > issued:
                raise ValueError(f"Future reading for {cells[0]}")
            row["observed_at"] = stamp.isoformat(timespec="minutes")
            if now - stamp > timedelta(hours=1):
                row["unavailable_reason"] = "Reading over one hour old"
            else:
                row.update(pm10_ug_m3=int(cells[3]), pm2_5_ug_m3=int(cells[4]),
                           pm2_5_hour_ug_m3=int(cells[5]), category=cells[6])
        rows.append(row)
    return issued, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="exact station name or city before parentheses (default all)")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "EPA Tasmania", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"epa.tas.gov.au"}, timeout=10, max_bytes=1500000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        issued, rows = parse_table(page, now)
        total = len(rows)
        if args.station is not None:
            query = args.station.strip().casefold()
            rows = [r for r in rows if query in (r["station"].casefold(), r["station"].split(" (")[0].casefold())]
            if len(rows) != 1:
                raise InputError("Unknown or ambiguous station. Omit --station for the full list.")
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid EPA air table: {exc}", meta)
    meta.update(latest_data=issued.isoformat(timespec="minutes"), table_stations=total, returned=len(rows),
                unavailable=sum(bool(r["unavailable_reason"]) for r in rows), paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{NOTICE} {LICENCE}\n{URL}\nRetrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['table_stations']} stations • table {meta['latest_data']}")
        print("Station | observed AEST | PM10 | PM2.5 | hourly PM2.5 (µg/m³) | category")
        for r in result["results"]:
            if r["unavailable_reason"]:
                print(r["station"], r["observed_at"] or "time unknown", r["unavailable_reason"], sep=" | ")
            else:
                print(r["station"], r["observed_at"], r["pm10_ug_m3"], r["pm2_5_ug_m3"],
                      r["pm2_5_hour_ug_m3"], r["category"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
