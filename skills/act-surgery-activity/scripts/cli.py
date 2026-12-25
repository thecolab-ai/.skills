#!/usr/bin/env python3
"""Read monthly ACT public hospital elective surgery waiting list activity."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/re73-d7cs.json"
TOTAL = BASE + "?$select=count(*),max(:updated_at)"
URL = BASE + "?$select=*,:updated_at&$limit=5001"
LOCATIONS = {"act": "ACT", "canberra": "Canberra Hospital", "north": "North Canberra Hospital"}
ADDED = "Additions to the elective surgery waiting list"
SURGERY = "Removals from the elective surgery waiting list for surgery"
OTHER = "Removals from the elective surgery waiting list for reasons other than surgery"
EXPECTED = {(ADDED, "All"), (OTHER, "All")} | {
    (SURGERY, category) for category in ("All", "Urgent", "Semi-urgent", "Non-urgent")
}
TZ = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(total, rows, now):
    if not isinstance(rows, list) or len(rows) > 5000 or total["count"] != str(len(rows)):
        raise ValueError("Truncated or oversized table")
    stamp = total.get("max_updated_at")
    if not rows:
        if stamp is not None:
            raise ValueError("Inconsistent source update")
        return {}
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now or max(r[":updated_at"] for r in rows) != stamp:
        raise ValueError("Inconsistent source update")
    reports = {}
    for row in rows:
        label, year_text = row["time_period"].split()
        year, month = int(year_text), MONTHS.index(label) + 1
        period = datetime(year, month, 1).date()
        start = year if month >= 7 else year - 1
        if (row["financial_year"] != f"{start}-{(start+1)%100:02d}"
                or period >= updated.astimezone(now.tzinfo).date().replace(day=1)):
            raise ValueError("Invalid financial year or unfinished reporting month")
        location = row["location"]
        key = row["measure"], row["clinical_urgency_category"]
        group = reports.setdefault(period, {}).setdefault(location, {})
        if (location not in LOCATIONS.values() or key not in EXPECTED or key in group
                or row["unit_of_measure"] != "Number"):
            raise ValueError("Unexpected or duplicate activity record")
        record = dict(row)
        del record[":updated_at"]
        for field in ("monthly_outcome", "financial_year_to_date_outcome"):
            if not re.fullmatch(r"[0-9]+", row[field]):
                raise ValueError("Invalid activity count")
            record[field] = int(row[field])
        group[key] = record
    for group in reports.values():
        if set(group) != set(LOCATIONS.values()) or any(set(g) != EXPECTED for g in group.values()):
            raise ValueError("Incomplete hospital or urgency breakdown")
    return reports


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--location", choices=LOCATIONS, help="default all locations including ACT total")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence="Australian Capital Territory. No dataset-specific licence stated.")
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM")
        total, = fetch(TOTAL)
        time.sleep(1)
        rows = fetch(URL)
        now = datetime.now(ZoneInfo(TZ))
        reports = parse(total, rows, now)
        meta.update(timezone=TZ, portal_update=total.get("max_updated_at"),
                    retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    total=len(rows), paging_complete=True)
        if not reports:
            meta.update(latest_data=None, report_month=None, stale=False, returned=0,
                        note="No activity rows published. Surgery counts, queue size and wait times are unknown.")
            return result_envelope([], meta)
        latest = max(reports)
        period = datetime.strptime(args.month, "%Y-%m").date() if args.month else latest
        if period not in reports:
            raise Invalid(f"No published activity for {args.month}. Latest {latest:%Y-%m}")
        result = [record for loc, group in reports[period].items()
                  if not args.location or LOCATIONS[args.location] == loc for record in group.values()]
        lag = (now.year - latest.year) * 12 + now.month - latest.month
        meta.update(latest_data=latest.strftime("%Y-%m"), report_month=period.strftime("%Y-%m"),
                    stale=lag > 3, returned=len(result),
                    note=("Latest period over three calendar months behind. " if lag > 3 else "") +
                         "Historical counts. ACT and All are totals. Queue size and wait times unknown.")
        return result_envelope(result, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify activity data: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['report_month'] or 'No month listed'} {TZ} | latest {m['latest_data'] or 'unknown'} | {m['note']}")
        print(f"{m['returned']}/{m['total']} rows | {m['licence']} | {URL}")
        print(f"Portal updated {m['portal_update'] or 'unknown'} | retrieved {m['retrieved_at']}")
        for r in data["results"]:
            print(r["location"], r["measure"], r["clinical_urgency_category"],
                  "| month", r["monthly_outcome"], "|", r["financial_year"], "YTD",
                  r["financial_year_to_date_outcome"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
