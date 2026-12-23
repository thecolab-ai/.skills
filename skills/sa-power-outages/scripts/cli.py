#!/usr/bin/env python3
"""Read visible events from SA Power Networks' current outage map."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://outage.apps.sapowernetworks.com.au/Outages/GetPublicisedCurrentOutages"
PUBLISHER = "SA Power Networks"
LICENCE = "© SA Power Networks. All rights reserved. Reproduction requires permission."
NOTICE = ("Current map listings only. Individual supply unknown. Each count covers the whole event. "
          "Restoration times are estimates. Times interpreted as Adelaide local time.")
CENTRAL = {"5000": "Adelaide", "5006": "North Adelaide"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(raw, fmt="%Y-%m-%dT%H:%M:%S"):
    dt = datetime.strptime(raw, fmt).replace(tzinfo=ZoneInfo("Australia/Adelaide"))
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Adelaide time at daylight saving change")
    return dt


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid {key}")
    return value.strip()


def parse(feed, area, now):
    if (set(feed) != {"currentOutages", "lastUpdated", "searchCriteria"}
            or feed["searchCriteria"]["isEmpty"] is not True):
        raise ValueError("Changed, paged or filtered map response")
    stamp = local_time(feed["lastUpdated"])
    if not timedelta(0) <= now - stamp <= timedelta(minutes=20):
        raise ValueError(f"Stale or future outage feed updated {stamp.isoformat()}")
    events = feed["currentOutages"]
    if not isinstance(events, list) or not events:
        raise ValueError("No current map records. Supply unknown.")
    seen = set()
    selected = []
    for row in events:
        key = field(row, "jobID")
        count, maintenance = row["affectedCustomers"], row["isPaw"]
        if key in seen or type(maintenance) is not bool:
            raise ValueError("Repeated event or invalid maintenance flag")
        seen.add(key)
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("Invalid customer count")
        start = local_time(row["startDateTime"])
        raw = row["estimatedRestoration"]
        end = None if raw in (None, "", "0001-01-01T00:00:00") else local_time(raw)
        if end and end < start:
            raise ValueError("Restoration estimate before start")
        entries = row["affectedSuburbs"]
        if not isinstance(entries, list) or not entries:
            raise ValueError("Missing affected suburbs")
        areas = []
        for entry in entries:
            postcode = field(entry, "postcode")
            if len(postcode) != 4 or not postcode.isdecimal():
                raise ValueError("Invalid postcode")
            # The operator's map uses suburb aliases for street-based central listings.
            suburb = CENTRAL.get(postcode) or field(entry, "name")
            item = dict(suburb=suburb, postcode=postcode)
            if item not in areas:
                areas.append(item)
        if area and not any(area.casefold() in (a["suburb"].casefold(), a["postcode"]) for a in areas):
            continue
        selected.append(dict(areas=areas, affected_customers=count, maintenance=maintenance,
                             start=start.isoformat(), estimated_restoration=end.isoformat() if end else None,
                             estimate_elapsed=end <= now if end else None))
    if not selected:
        raise InputError("No matching suburb or postcode on map. Supply unknown. Omit --area to list events.")
    return stamp, selected, len(events)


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
            print(f"sa-power-outages: {message} ({URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        area = args.area.strip() if args.area is not None else None
        if area == "":
            raise InputError("Area cannot be blank")
        feed = nzfetch.fetch_json(URL, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"outage.apps.sapowernetworks.com.au"})
        stamp, rows, total = parse(feed, area, datetime.now(timezone.utc))
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked, try an Australian connection: {exc}", exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Invalid map response, Australian access may be required: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ZoneInfoNotFoundError) as exc:
        return fail(6, f"Invalid SA Power Networks map data or missing time zone: {exc}")

    meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(total_events=total, returned=len(rows), paging_complete=True, notice=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{NOTICE}")
        print(f"Map updated {stamp.isoformat()}. Showing {len(rows)}/{total} events in one response.")
        for r in rows:
            areas = ", ".join(f"{a['suburb']} {a['postcode']}" for a in r["areas"])
            count = r["affected_customers"] if r["affected_customers"] is not None else "unknown"
            elapsed = " (elapsed)" if r["estimate_elapsed"] else ""
            print(f"{areas} | {count} customers | maintenance: {r['maintenance']}")
            print(f"  Start {r['start']} | estimated restoration {r['estimated_restoration'] or 'unknown'}{elapsed}")
        print(f"Retrieved {meta['retrieved_at']} from {URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
