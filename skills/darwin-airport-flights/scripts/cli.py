#!/usr/bin/env python3
"""Read Darwin Airport's rolling arrivals and departures board."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.darwinairport.com.au/api/flights"
OWNER = "Darwin International Airport"
ZONE = timezone(timedelta(hours=9, minutes=30))
NOTICE = ("Partial rolling board only. Refresh time unknown. Blank status, gate or estimate means unknown. "
          "Estimates may change.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def string(value, optional=False):
    if not isinstance(value, str) or not value.isprintable() or "\ufffd" in value:
        raise ValueError("Invalid flight field")
    if optional and not value.strip():
        return None
    if not value.strip():
        raise ValueError("Missing required flight field")
    return value.strip()


def timestamp(value):
    return datetime.strptime(string(value), "%d/%m/%Y %H:%M:%S").replace(tzinfo=ZONE)


def parse_feed(feed, now):
    if not isinstance(feed, dict) or set(feed) != {"flight_set"}:
        raise ValueError("Unexpected or paginated flight board")
    data = feed["flight_set"]
    if (not isinstance(data, dict) or set(data) != {"airport", "date", "flights", "time_window", "version"}
            or data["airport"] != "DRW" or data["version"] != "1.2.0" or set(data["flights"]) != {"flight"}):
        raise ValueError("Changed airport feed")
    day = datetime.strptime(string(data["date"]), "%d/%m/%Y").date()
    start, end = map(timestamp, string(data["time_window"]).split(" - "))
    # The source supplies a 50-hour window but no independent refresh timestamp.
    if (end - start != timedelta(hours=50) or not timedelta(hours=47, minutes=45) <= end - now <= timedelta(hours=48, minutes=2)
            or day != (end - timedelta(hours=48)).date()):
        raise ValueError("Stale or inconsistent flight window. Status unknown.")
    flights = data["flights"]["flight"]
    if not isinstance(flights, list) or not flights:
        raise ValueError("Missing or incomplete flight board")
    rows = []
    seen = set()
    for r in flights:
        if (not isinstance(r, dict) or not isinstance(r.get("codeshare_flights"), list)
                or not isinstance(r.get("locations"), list) or not r["locations"]):
            raise ValueError("Unexpected flight or codeshare format")
        direction = {"A": "arrivals", "D": "departures"}[r["leg"]]
        number = string(r["flight_number"])
        scheduled = timestamp(r["scheduled_time"])
        estimated = timestamp(r["estimated_time"]) if "estimated_time" in r else None
        identity = (direction, number, scheduled)
        if identity in seen:
            raise ValueError("Duplicate board entry")
        seen.add(identity)
        # Match the public table's rolling filter, including delays across midnight.
        if max(scheduled, estimated or scheduled) < now - timedelta(hours=3) or scheduled > now + timedelta(hours=48):
            continue
        rows.append(dict(direction=direction, flight=number, airline_code=string(r["airline"]),
                         codeshares=[string(v) for v in r["codeshare_flights"]],
                         locations=[string(v) for v in r["locations"]],
                         scheduled=scheduled.isoformat(), estimated=estimated.isoformat() if estimated else None,
                         public_status=string(r.get("primary_remark", ""), True), gate=string(r.get("gate", ""), True)))
    if {r["direction"] for r in rows} != {"arrivals", "departures"}:
        raise ValueError("Missing direction or incomplete Darwin board")
    return day, start, end, sorted(rows, key=lambda r: r["scheduled"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=("arrivals", "departures"))
    parser.add_argument("--date", type=date.fromisoformat, help="local scheduled date YYYY-MM-DD")
    parser.add_argument("--flight", help="full flight number including airline, accepts codeshares")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    feed = nzfetch.fetch_json(URL, timeout=12, allowed_hosts={"www.darwinairport.com.au"}, max_bytes=2_000_000)
    now = datetime.now(timezone.utc)
    day, start, end, rows = parse_feed(feed, now)
    filtered = [r for r in rows if r["direction"] == args.direction
                and (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (args.flight is None or args.flight.strip().upper() in [r["flight"], *r["codeshares"]])]
    if not filtered:
        raise InputError("No matching flight on this rolling board. Status unknown.")
    meta = provenance(URL, OWNER, latest_data=day.isoformat(), retrieved_at=now.isoformat())
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, partial=True,
                warning=NOTICE, zone="Australia/Darwin", window_start=start.isoformat(), window_end=end.isoformat())
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Darwin flight board: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"Feed window {meta['window_start']} to {meta['window_end']}")
        print(f"{meta['total']} matches in unpaged feed. Australia/Darwin. {NOTICE}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline_code"], ", ".join(row["locations"]), row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("scheduled", "estimated", "gate")))
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
