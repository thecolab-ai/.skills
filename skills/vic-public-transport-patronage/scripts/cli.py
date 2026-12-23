#!/usr/bin/env python3
"""Read monthly Victorian patronage estimates by public transport mode."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

RESOURCE = "07141b34-08f7-430e-bf83-99e9462cc59f"
URL = f"https://opendata.transport.vic.gov.au/api/3/action/datastore_search?resource_id={RESOURCE}&limit=1000"
OWNER = "Department of Transport and Planning, Victoria"
MODES = ("Metropolitan train", "Metropolitan tram", "Metropolitan bus",
         "V/Line train", "V/Line coach", "Regional bus")
MONTHS = "January February March April May June July August September October November December".split()
ZONE = "Australia/Melbourne"


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse(data):
    result = data["result"]
    records = result["records"]
    if data["success"] is not True or result["resource_id"] != RESOURCE:
        raise ValueError("Unexpected DTP response")
    if (not isinstance(records, list) or not records or result["total_was_estimated"] is not False
            or type(result["total"]) is not int or len(records) != result["total"]):
        raise ValueError("Empty or incomplete patronage history")
    history = {}
    for record in records:
        if set(record) != {"_id", "Year", "Month", "Month name", *MODES}:
            raise ValueError("Changed patronage fields")
        year, month = int(record["Year"]), int(record["Month"])
        if not (2000 <= year <= 9999 and 1 <= month <= 12 and record["Month name"] == MONTHS[month-1]):
            raise ValueError("Invalid reporting month")
        key = year * 12 + month
        if key in history:
            raise ValueError("Duplicate reporting month")
        counts = {}
        for mode in MODES:
            raw = record[mode]
            counts[mode] = int(raw) if re.fullmatch(r"[0-9]+", str(raw)) else None
        if all(n is None for n in counts.values()):
            raise ValueError("No readable boarding estimates for a month")
        history[key] = {"month": f"{year:04d}-{month:02d}", "boardings": counts,
                        "unknown_modes": [k for k, v in counts.items() if v is None]}
    if max(history) - min(history) + 1 != len(history):
        raise ValueError("Missing months in DTP history")
    return [history[k] for k in sorted(history)]


def lookup(args, meta):
    if args.month is not None and not re.fullmatch("[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise InvalidInput("Use YYYY-MM")
    zone = ZoneInfo(ZONE)
    data = nzfetch.fetch_json(URL, timeout=10, allowed_hosts={"opendata.transport.vic.gov.au"}, max_bytes=2000000)
    today = datetime.now(zone).date()
    history = parse(data)
    latest = history[-1]["month"]
    age = (today.year - int(latest[:4])) * 12 + today.month - int(latest[-2:])
    if age < 1:
        raise ValueError(f"Latest month incomplete or in the future: {latest}")
    meta.update(latest_data=latest, first_month=history[0]["month"], timezone=ZONE,
                unit="estimated boardings", published=len(history), paging_complete=True)
    rows = history if args.all else [r for r in history if r["month"] == (args.month or latest)]
    if not rows:
        raise InvalidInput(f"Month outside published coverage {history[0]['month']} to {latest}")
    warnings = []
    if age > 3:
        warnings.append(f"Stale series ends {latest}, beyond the stated two-month publication lag.")
    if any(row["unknown_modes"] for row in rows):
        warnings.append("Partial figures. Missing or malformed source counts are unknown.")
    meta.update(returned=len(rows), warnings=warnings)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--month", help="YYYY-MM, default latest published")
    period.add_argument("--all", action="store_true", help="return every published month")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="Creative Commons Attribution 4.0")
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InvalidInput as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, f"System time zone data required for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                                 meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        payload = error_envelope(6, f"Invalid DTP data: {exc}", meta)

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · CC BY 4.0 · retrieved {meta['retrieved_at']}\n{URL}")
        print(f"{meta['returned']} of {meta['published']} months · through {meta['latest_data']} · {ZONE}")
        for warning in meta["warnings"]:
            print(warning)
        for row in payload["results"]:
            print(f"{row['month']} · estimated boardings")
            for mode, value in row["boardings"].items():
                print(f"  {mode:<20} {value if value is not None else 'unknown'}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
