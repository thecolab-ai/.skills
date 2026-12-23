#!/usr/bin/env python3
"""Read Lower Hunter water storage figures published by Hunter Water."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://api-waterstorage.hunterwater.com.au/api/samples"
DASHBOARD = "https://waterstorage.hunterwater.com.au/"
OWNER = "Hunter Water Corporation"
NOTICE = "© Hunter Water Corporation"
TERMS = "https://www.hunterwater.com.au/copyright-and-disclaimer"
SOURCES = {"Grahamstown": "Dam", "Chichester": "Dam", "Tomago": "Sandbeds", "Anna Bay": "Sandbeds"}
PERIODS = {"current": "current", "last_week": "lastWeek", "last_month": "lastMonth",
           "last_year": "lastYear"}
SCOPE = ("The total includes both dams and both sandbeds. Comparison dates are unspecified. "
         "Percent full does not indicate the operating target or restrictions.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def reading(entry, period):
    amount, capacity, percent = [entry[k][period] for k in ("levelAmount", "capacityAmount", "levelPercent")]
    if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in (amount, capacity, percent)):
        raise ValueError(f"Invalid volume or percentage for {period}")
    if not capacity or abs(100 * amount / capacity - percent) > 0.011:
        raise ValueError(f"Inconsistent percentage for {period}")
    return dict(storage_ml=amount, capacity_ml=capacity, percent_full=percent)


def parse(data, now):
    if data["status"] != 200 or set(data) - {"status", "response", "time"}:
        raise ValueError("Unexpected response status or paging fields")
    body = data["response"]
    if set(body) != {"total", "reservoirs", "updated"}:
        raise ValueError("Unexpected storage fields or pagination")
    stamp = datetime.fromisoformat(body["updated"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or not -timedelta(minutes=5) <= now - stamp <= timedelta(hours=48):
        raise ValueError("Missing timezone, stale or future update")
    sources = body["reservoirs"]
    if (not isinstance(sources, list) or len(sources) != len(SOURCES)
            or {r["label"]: r["type"] for r in sources} != SOURCES):
        raise ValueError("Missing, duplicate or unrecognised water source")
    rows = []
    for entry in [dict(body["total"], label="Total", type="Combined"), *sources]:
        row = dict(name=entry["label"], source_type=entry["type"])
        for key, period in PERIODS.items():
            row[key] = reading(entry, period)
        rows.append(row)
    for period in PERIODS:
        for unit in ("storage_ml", "capacity_ml"):
            observed = sum(row[period][unit] for row in rows[1:])
            if abs(observed - rows[0][period][unit]) > 0.01:
                raise ValueError(f"Inconsistent combined {unit} for {period}")
    return stamp, rows


def display(meta, rows):
    print(f"{NOTICE} · {URL}\n{DASHBOARD} · Terms {TERMS}")
    print(f"Updated {meta['updated_local']} (NSW) · retrieved {meta['retrieved_at']}")
    print(f"{len(rows)} of {meta['total_rows']} rows. {SCOPE}")
    for row in rows:
        print(f"{row['name']} ({row['source_type']})")
        for period in PERIODS:
            value = row[period]
            print(f"  {period.replace('_', ' ')}  {value['storage_ml']:,} ML / "
                  f"{value['capacity_ml']:,} ML  {value['percent_full']}%")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Total or one source name", type=lambda s: s.strip().title(),
                        choices=["Total", *SOURCES])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=f"{NOTICE}. Conditions apply. {TERMS}")
    meta.update(source_page=DASHBOARD, scope=SCOPE, timezone="Australia/Sydney")
    try:
        args = parser.parse_args(argv)
        data = nzfetch.fetch_json(URL, allowed_hosts={"api-waterstorage.hunterwater.com.au"},
                                  timeout=12, max_bytes=50_000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        stamp, rows = parse(data, now)
        matches = [r for r in rows if not args.name or r["name"] == args.name]
        meta.update(latest_data=data["response"]["updated"], total_rows=len(rows), matched=len(matches),
                    updated_local=stamp.astimezone(ZoneInfo("Australia/Sydney")).isoformat(),
                    paging_complete=True)
        payload = result_envelope(matches, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify storage data: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        display(meta, matches)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
