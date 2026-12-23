#!/usr/bin/env python3
"""Read visible events from Western Power's WA outage map."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.westernpower.com.au/api/corp/outage/all-outages"
PUBLISHER = "Western Power"
LICENCE = "© Western Power. Personal non-commercial use relating to your own energy consumption only."
NOTICE = ("Map listings only. Feed freshness unknown. Customer counts cover whole events. "
          "Restoration times are estimates. Supply at individual properties is unknown.")
AWST = timezone(timedelta(hours=8))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Missing or invalid event time")
    return datetime.strptime(value, "%Y%m%dT%H%M%S%z").astimezone(AWST)


def parse(feed, area, now):
    if not isinstance(feed, list) or not feed:
        raise ValueError("Empty or changed map feed. Outages unknown.")
    seen = set()
    rows = []
    for event in feed:
        if not isinstance(event, dict) or type(event.get("onMap")) is not bool:
            raise ValueError("Unknown event visibility")
        if not event["onMap"]:
            continue
        key = event.get("outageId")
        areas = event.get("areas")
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("Missing or repeated map event ID")
        seen.add(key)
        if not isinstance(areas, list) or not areas or not all(isinstance(s, str) and s.strip() for s in areas):
            raise ValueError("Missing map event areas")
        kind = event.get("outageType")
        if kind not in ("F", "U"):
            raise ValueError("Unrecognised outage type")
        customers = event["affectedCustomers"]
        if customers is not None and (type(customers) is not int or customers < 0):
            raise ValueError("Invalid affected customer count")
        updated = timestamp(event["outageUpdatedTime"])
        start = timestamp(event["startTime"])
        raw_end = event["restorationTime"]
        end = timestamp(raw_end) if raw_end is not None else None
        if updated > now or (end and end < start):
            raise ValueError("Inconsistent event times")
        if area and area.casefold() not in {s.strip().casefold() for s in areas}:
            continue
        flags = []
        if now - updated > timedelta(hours=2):
            flags.append("update_over_two_hours_old")
        if end is None:
            flags.append("restoration_time_unknown")
        elif end <= now:
            flags.append("estimate_elapsed")
        if customers is None:
            flags.append("customers_unknown")
        rows.append(dict(outage_id=key, source_type=kind, areas=areas, affected_customers=customers,
                         start=start.isoformat(), estimated_restoration=end.isoformat() if end else None,
                         updated_at=updated.isoformat(), flags=flags))
    if not seen:
        raise ValueError("No map-visible events supplied. Outages unknown.")
    if not rows:
        raise InputError("No exact area match on the visible map. Supply unknown. Omit --area to list events.")
    return rows, len(seen)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="exact suburb or locality name, ignoring case")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"wa-power-outages: {message} ({URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.area.strip() if args.area is not None else None
        if area == "":
            raise InputError("Area cannot be blank")
        feed = nzfetch.fetch_json(URL, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"www.westernpower.com.au"})
        rows, total = parse(feed, area, datetime.now(timezone.utc))
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid map response: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, OverflowError) as exc:
        return fail(6, f"Invalid Western Power data: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=max(r["updated_at"] for r in rows))
    meta.update(visible_events=total, returned=len(rows), paging_complete=True, notice=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{NOTICE}")
        print(f"{len(rows)} of {total} visible events in one response. Times in AWST.")
        for r in rows:
            count = r["affected_customers"] if r["affected_customers"] is not None else "unknown"
            print(f"{r['outage_id']} ({r['source_type']}) {', '.join(r['areas'])} | {count} customers")
            print(f"  Start {r['start']} | estimated restoration {r['estimated_restoration'] or 'unknown'}")
            print(f"  Updated {r['updated_at']} {' '.join(r['flags'])}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
