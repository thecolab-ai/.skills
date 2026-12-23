#!/usr/bin/env python3
"""Read visible events from CitiPower and Powercor's Victorian outage map."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://s3-ap-southeast-2.amazonaws.com/cppc-outage/outages.json"
PUBLISHER = "CitiPower and Powercor Australia"
LICENCE = "© CitiPower and Powercor Australia. No open licence identified."
NOTICE = ("Reported listings only. Individual supply unknown. Restoration times are estimates. "
          "Each order includes all its towns, even when filtered.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(raw, fmt="%H:%M %d-%m-%Y"):
    dt = datetime.strptime(raw, fmt).replace(tzinfo=ZoneInfo("Australia/Melbourne"))
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Melbourne time at daylight saving change")
    return dt


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid {key}")
    return value.strip()


def parse(feed, area, now):
    if set(feed) != {"ROWSET"} or set(feed["ROWSET"]) != {"createDateTime", "ROW"}:
        raise ValueError("Changed feed or pagination")
    stamp = local_time(feed["ROWSET"]["createDateTime"], "%Y-%m-%dT%H:%M:%S")
    if not timedelta(0) <= now - stamp <= timedelta(minutes=20):
        raise ValueError(f"Stale or future outage feed created {stamp.isoformat()}")
    rows = feed["ROWSET"]["ROW"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("No map rows. Outage coverage unknown")
    orders = {}
    seen = set()
    for row in rows:
        key = field(row, "ORDER_ID")
        business = field(row, "BUSINESS")
        if business not in ("Powercor", "CitiPower"):
            raise ValueError("Unknown distributor")
        order = orders.setdefault(key, dict(order_id=key, distributor=business, customers=0, areas=[]))
        town, postcode = field(row, "TOWN"), field(row, "POSTCODE")
        count = field(row, "CUSTOMERS")
        if (len(postcode) != 4 or not postcode.isdecimal() or not count.isdecimal()
                or order["distributor"] != business or (key, town, postcode) in seen):
            raise ValueError("Invalid or repeated outage area or customer count")
        seen.add((key, town, postcode))
        raw = row["ETR"]
        end = None if raw in (None, "", "Unknown") else local_time(raw)
        start = local_time(row["START_TIME"])
        if end and end < start:
            raise ValueError("Restoration estimate before start")
        order["customers"] += int(count)
        order["areas"].append(dict(
            town=town, postcode=postcode, customers=int(count), cause=field(row, "CAUSE"),
            crew_status=field(row, "CREW_STATUS"), start=start.isoformat(),
            estimated_restoration=end.isoformat() if end else None,
            estimate_elapsed=end <= now if end else None))
    selected = [o for o in orders.values() if not area or any(
        area.casefold() in (a["town"].casefold(), a["postcode"]) for a in o["areas"])]
    if not selected:
        raise InputError("No matching suburb or postcode on map. Supply unknown. Omit --area to list orders.")
    return stamp, selected, len(orders)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="exact town name or four-digit postcode")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"vic-powercor-outages: {message} ({URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.area.strip() if args.area is not None else None
        if area == "":
            raise InputError("Area cannot be blank")
        feed = nzfetch.fetch_json(URL, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"s3-ap-southeast-2.amazonaws.com"})
        stamp, rows, total = parse(feed, area, datetime.now(timezone.utc))
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid map response: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ZoneInfoNotFoundError) as exc:
        return fail(6, f"Invalid Victorian map data or missing time zone: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(total_orders=total, returned=len(rows), paging_complete=True, notice=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{NOTICE}")
        print(f"Map created {stamp.isoformat()} (Melbourne). Showing {len(rows)}/{total} orders in one file.")
        for r in rows:
            print(f"{r['distributor']} {r['order_id']} | {r['customers']} customers across all areas")
            for a in r["areas"]:
                elapsed = " (elapsed)" if a["estimate_elapsed"] else ""
                print(f"  {a['town']} {a['postcode']} | {a['customers']} customers | {a['cause']} | {a['crew_status']}")
                print(f"  Start {a['start']} | estimated restoration {a['estimated_restoration'] or 'unknown'}{elapsed}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
