#!/usr/bin/env python3
"""Read the public Cairns and Mackay airport flight boards."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://flights.nqa.au/v1/flights"
OWNER = "North Queensland Airports"
TERMS = "Airport website terms apply. No open licence stated."
LOCAL = timezone(timedelta(hours=10))
AIRPORTS = {"CNS": "Cairns", "MKY": "Mackay"}
DIRECTIONS = {"A": "arrivals", "D": "departures"}
NOTICE = "Partial rolling board only. Times may change. Missing public status is unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def string(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("Invalid public board field")
    return value.strip()


def timestamp(value):
    stamp = datetime.fromisoformat(string(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return stamp


def local_time(value):
    if value is None:
        return None
    if timestamp(value).utcoffset() != timedelta(hours=10):
        raise ValueError("Expected AEST flight time")
    return value


def display_number(value):
    if value is None:
        return None
    return re.sub(r"^0(?=\d)", "", re.sub(r"^[DI](?=\d)", "", string(value)))


def parse_feed(feed, now):
    if (not isinstance(feed, dict) or not isinstance(feed.get("flights"), list)
            or not feed["flights"] or type(feed.get("count")) is not int
            or feed["count"] != len(feed["flights"])
            or set(feed) - {"flights", "count", "sourceTimestamp", "generatedAt", "receivedAt",
                            "changedAt", "stale", "staleReasons", "ageSeconds", "sourceAgeSeconds"}):
        raise ValueError("Empty, changed or incomplete flight board")
    source = timestamp(feed["sourceTimestamp"])
    generated = timestamp(feed["generatedAt"])
    if (feed.get("stale") is not False or feed.get("staleReasons") != []
            or not now - timedelta(minutes=15) <= source <= generated <= now + timedelta(minutes=2)):
        raise ValueError("Flight board stale or future-dated. Current status unknown.")
    seen = set()
    rows = []
    for item in feed["flights"]:
        if not isinstance(item, dict) or item.get("public") not in ("P", "N"):
            raise ValueError("Flight visibility unknown")
        if item["public"] != "P":
            continue
        key = string(item["id"])
        if key in seen:
            raise ValueError("Duplicate public flight entry")
        seen.add(key)
        airport = string(item["airport"])
        direction = DIRECTIONS[item["direction"]]
        scheduled = local_time(item["scheduled"])
        if airport not in AIRPORTS or not scheduled:
            raise ValueError("Unexpected airport or missing scheduled time")
        if scheduled[:10] < now.astimezone(LOCAL).date().isoformat():
            continue
        flight = string(item["airline"]) + string(item["flightNumber"])
        if flight != item["flight"] or not isinstance(item["codeShares"], list):
            raise ValueError("Unexpected flight or codeshares")
        rows.append(dict(airport=airport, direction=direction, flight=flight,
                         codeshares=[string(v) for v in item["codeShares"]],
                         port=string(item["port"]["name"]), port_iata=string(item["port"]["iata"]),
                         scheduled=scheduled, estimated=local_time(item["estimated"]),
                         actual=local_time(item["actual"]), terminal=string(item["terminal"], True),
                         gate=display_number(item["gate"]),
                         baggage=display_number(item["carousel"]) if direction == "arrivals" else None,
                         public_status=string(item["status"]["public"], True)))
    if not rows:
        raise ValueError("No current public board entries")
    return sorted(rows, key=lambda r: r["scheduled"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--airport", required=True, type=str.upper, choices=AIRPORTS, help="CNS Cairns or MKY Mackay")
    parser.add_argument("direction", choices=DIRECTIONS.values())
    parser.add_argument("--date", type=date.fromisoformat, help="scheduled AEST date YYYY-MM-DD (default all listed from today)")
    parser.add_argument("--flight", help="full flight number including airline, accepts codeshares")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    feed = nzfetch.fetch_json(URL, timeout=10, allowed_hosts={"flights.nqa.au"}, max_bytes=3_000_000)
    now = datetime.now(timezone.utc)
    rows = parse_feed(feed, now)
    filtered = [r for r in rows if r["airport"] == args.airport and r["direction"] == args.direction
                and (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (args.flight is None or args.flight.strip().upper() in [r["flight"], *r["codeshares"]])]
    if not filtered:
        raise InputError("No match on the current public board. Flight status unknown.")
    meta = provenance(URL, OWNER, licence=TERMS, latest_data=feed["sourceTimestamp"], retrieved_at=now.isoformat())
    meta.update(total=len(filtered), paging_complete=True, partial=True, warning=NOTICE, zone="AEST (UTC+10)")
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code, message = 6, "Unexpected public flight board format"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.UnexpectedReply):
            message = "Invalid flight board response"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        elif isinstance(exc, ValueError):
            message = str(exc)
        payload = error_envelope(code, message, provenance(URL, OWNER, licence=TERMS),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matches in one unpaged feed. {meta['zone']}. {NOTICE}")
        for row in payload["results"]:
            print(row["airport"], row["direction"], row["flight"], row["port"], row["port_iata"],
                  row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in
                                     ("scheduled", "estimated", "actual", "terminal", "gate", "baggage")))
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
