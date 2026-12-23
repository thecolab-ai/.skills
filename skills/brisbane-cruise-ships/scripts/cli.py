#!/usr/bin/env python3
"""Read one arrival month of scheduled Brisbane International Cruise Terminal calls."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.portbris.com.au/documents/d/port-of-brisbane/shippingscheduledata"
OWNER = "Port of Brisbane Pty Ltd"
LICENCE = "Port of Brisbane copyright. See https://www.portbris.com.au/disclaimer"
AEST = timezone(timedelta(hours=10))
FIELDS = {"Name", "Arrival Date", "Arrival Time", "Departure Date", "Departure Time",
          "Agent", "Wharf", "Type Of Call"}
NOTICE = ("Scheduled only, subject to change. Source update time and coverage unknown. "
          "Times interpreted as Brisbane local time (AEST, UTC+10).")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(row, event):
    day, clock = row[event + " Date"], row[event + " Time"]
    if not re.fullmatch(r"[0-9]{4}", clock):
        raise ValueError(f"Unexpected {event} time")
    parsed = datetime.strptime(day + " " + clock, "%d/%m/%Y 12:00:00 AM %H%M")
    return parsed.replace(tzinfo=AEST).isoformat(timespec="minutes")


def parse(payload, today):
    if (not isinstance(payload, dict) or set(payload) != {"data"}
            or not isinstance(payload["data"], list) or not payload["data"]):
        raise ValueError("Missing or changed unpaged schedule")
    calls = []
    seen = set()
    for row in payload["data"]:
        if (not isinstance(row, dict) or set(row) != FIELDS
                or not all(isinstance(v, str) and v.strip() and "\ufffd" not in v for v in row.values())):
            raise ValueError("Missing or changed schedule fields")
        if row["Wharf"].strip() != "BICT":
            continue
        arrival, departure = timestamp(row, "Arrival"), timestamp(row, "Departure")
        key = (arrival, row["Name"].strip().casefold())
        if key in seen or departure < arrival:
            raise ValueError("Duplicate call or departure before arrival")
        seen.add(key)
        calls.append(dict(ship=row["Name"].strip(), arrival=arrival, departure=departure,
                          wharf="BICT", call_type=row["Type Of Call"].strip()))
    if not calls:
        raise ValueError("No BICT calls in source")
    calls.sort(key=lambda c: c["arrival"])
    if calls[-1]["departure"][:10] < today.isoformat():
        raise ValueError("Stale schedule, no current or future calls remain")
    return calls


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", metavar="YYYY-MM", help="arrival month (default current Brisbane month)")
    parser.add_argument("--ship", help="full ship name, case insensitive")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if args.month is not None and not re.fullmatch("20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise InputError("Use YYYY-MM for the arrival month")
    if args.ship is not None and not args.ship.strip():
        raise InputError("Provide a ship name")
    payload = nzfetch.fetch_json(URL, timeout=12, max_bytes=3_000_000)
    meta = provenance(URL, OWNER, licence=LICENCE)
    today = datetime.now(AEST).date()
    month = args.month or today.strftime("%Y-%m")
    calls = parse(payload, today)
    results = [c for c in calls if c["arrival"][:7] == month
               and (args.ship is None or c["ship"].casefold() == args.ship.strip().casefold())]
    if not results:
        raise InputError(f"No matching BICT arrival listed for {month}. Schedule coverage is unknown.")
    meta.update(total=len(results), arrival_month=month, last_listed_arrival=calls[-1]["arrival"],
                paging_complete=True, notice=NOTICE)
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        msg = f"network error: {exc}" if code in (4, 5) else str(exc)
        payload = error_envelope(code, msg, provenance(URL, OWNER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matches in one unpaged file. {NOTICE}")
        for row in payload["results"]:
            print(f"{row['arrival']} to {row['departure']}  {row['ship']}  BICT  {row['call_type']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
