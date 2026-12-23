#!/usr/bin/env python3
"""Read monthly traffic counts and peak travel times on Brisbane City Council corridors."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Brisbane City Council"
HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/traffic-management-key-corridor-monthly-performance-report"
AEST = timezone(timedelta(hours=10))
METRICS = {
    "avg_weekday_daily_traffic_veh_day": "weekday_vehicles_per_day",
    "avg_veh_hr_am_peak_7_9am": "am_vehicles_per_hour",
    "avg_veh_hr_pm_peak_4_7pm": "pm_vehicles_per_hour",
    "travel_time_am_peak_7_9am_seconds": "am_seconds",
    "travel_time_pm_peak_4_7pm_seconds": "pm_seconds",
    "speed_am_peak_7_9am_km_hr": "am_km_h",
    "speed_pm_peak_4_7pm_km_hr": "pm_km_h",
}
NOTE = ("Monthly report. AM 07:00–09:00 and PM 16:00–19:00 AEST (UTC+10). "
        "Null values are unknown. No live travel times.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest reported month")
    parser.add_argument("--road", help="substring of the corridor name")
    parser.add_argument("--site", type=int, help="exact numerical site ID")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])", args.month):
        raise InputError("use YYYY-MM")
    if (args.road is not None and not args.road.strip()) or (args.site is not None and args.site < 1):
        raise InputError("use a nonblank road or positive site ID")
    return args


def get(url, limit, **params):
    data = nzfetch.fetch_json(url + "/records?" + urlencode(dict(limit=limit, **params)),
                              allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
    rows, total = data["results"], data["total_count"]
    if (not isinstance(rows, list) or type(total) is not int or total < 0
            or len(rows) != min(total, limit) or "error" in data):
        raise ValueError("inconsistent page count")
    return rows, total


def routes():
    rows, total = get(URL + "-routes", 100)
    if total < 1 or total >= 100:
        raise ValueError("missing or oversized route directory")
    sites = {}
    for row in rows:
        key = row["site_id"]
        if type(key) is not int or key <= 0 or key in sites:
            raise ValueError("missing or duplicate route ID")
        sites[key] = {"site_id": key}
        for field in ("site", "start_intersection", "end_intersection", "region"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError("invalid " + field)
            sites[key][field] = row[field].strip()
    return sites


def period(row):
    y, m = row["year"], row["month"]
    if not isinstance(y, str) or not re.fullmatch("[1-9][0-9]{3}", y) or type(m) is not int or not 1 <= m <= 12:
        raise ValueError("invalid source period")
    return f"{y}-{m:02d}"


def measurement(value):
    if value is None or value == "NA":
        return None
    if isinstance(value, str) and re.fullmatch("[0-9]+", value):
        return int(value)
    if type(value) in (float, int) and math.isfinite(value) and value >= 0:
        return value
    raise ValueError("invalid traffic measurement")


def lookup(args, meta):
    sites = routes()
    params = dict(order_by="year DESC, month DESC, site_id ASC")
    if args.month:
        params["where"] = f"year = '{args.month[:4]}' AND month = {int(args.month[5:])}"
    # One extra record establishes the month boundary in descending order.
    rows, total = get(URL, len(sites) + 1, **params)
    if not rows and args.month:
        raise InputError("No report for that month")
    if len(rows) < len(sites):
        raise ValueError("incomplete monthly report")
    month = period(rows[0])
    now = datetime.now(AEST)
    if month > now.strftime("%Y-%m") or (args.month and month != args.month):
        raise ValueError("unexpected report month")
    if total > len(sites) and (args.month or period(rows[-1]) >= month):
        raise ValueError("unexpected additional rows for month")
    report = {}
    for row in rows[:len(sites)]:
        key = row["site_id"]
        if type(key) is not int or key not in sites or key in report or period(row) != month:
            raise ValueError("incomplete month, duplicate or unmatched route")
        report[key] = sites[key] | {name: measurement(row[k]) for k, name in METRICS.items()}
    found = [r for key, r in sorted(report.items()) if (not args.site or key == args.site)
             and (not args.road or args.road.strip().casefold() in r["site"].casefold())]
    if not found:
        raise InputError("No matching corridor name or ID")
    note = NOTE
    if (now.year - int(month[:4])) * 12 + now.month - int(month[5:]) > 2:
        note = "Report more than two calendar months old. " + note
    meta.update(provenance(URL, OWNER, licence="CC BY 4.0", latest_data=month),
                routes_url=URL + "-routes", report_month=month, scope=note, report_sites=len(report),
                total_matches=len(found), returned=len(found), paging_complete=True)
    return result_envelope(found, meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {URL} · retrieved {m['retrieved_at']}")
    print(f"{m['report_month']} · all {m['returned']} matches from {m['report_sites']} sites. {m['scope']}")
    for row in result["results"]:
        r = {k: v if v is not None else "unknown" for k, v in row.items()}
        print("#{site_id} {site} · {start_intersection} to {end_intersection}".format(**r))
        print("  Average weekday {weekday_vehicles_per_day} vehicles/day".format(**r))
        for key in ("am", "pm"):
            print(f"  {key.upper()} {r[key + '_vehicles_per_hour']} vehicles/h · "
                  f"{r[key + '_seconds']} seconds · {r[key + '_km_h']} km/h")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(URL, OWNER)
    retry = None
    try:
        args = arguments(argv)
        result = lookup(args, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"Brisbane traffic request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"invalid Brisbane traffic response: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
