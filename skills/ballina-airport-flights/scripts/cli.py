#!/usr/bin/env python3
"""Read Ballina Byron Gateway Airport's rolling arrivals and departures board."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://ballinabyronairport.com.au/wp-json/bnk/v1/flights"
OWNER = "Ballina Byron Gateway Airport"
ZONE = ZoneInfo("Australia/Sydney")
NOTICE = ("Partial rolling board only. Refresh time unknown. Blank status, gate or estimate means unknown. "
          "Estimates may change.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def string(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or not value.isprintable() or "\ufffd" in value:
        raise ValueError("Invalid flight field")
    if optional and not value.strip():
        return None
    if not value.strip():
        raise ValueError("Missing required flight field")
    return value.strip()


def timestamp(value):
    return datetime.strptime(string(value), "%d/%m/%Y %H:%M:%S")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def flight_key(value):
    return plain(value).replace(" ", "")


def flight_row(r, direction, number, scheduled):
    if (not isinstance(r.get("codeshare_flights", []), list)
            or not isinstance(r.get("locations"), list) or not r["locations"]):
        raise ValueError("Unexpected flight or codeshare format")
    estimate = string(r.get("estimated_time"), True)
    row = dict(direction=direction, flight=number, airline_code=string(r["airline"]),
               codeshares=[string(v) for v in r.get("codeshare_flights", [])],
               locations=[string(v) for v in r["locations"]],
               operational_date=datetime.strptime(string(r["operational_date"]), "%d/%m/%Y").date().isoformat(),
               estimated=timestamp(estimate).isoformat() if estimate else None,
               scheduled=scheduled.isoformat(), public_status=string(r.get("status"), True),
               remark=string(r.get("primary_remark"), True), gate=string(r.get("gate"), True))
    for key in ("actual", "scheduled_boarding", "actual_boarding"):
        try:
            value = string(r.get(key + "_time"), True)
            row[key] = timestamp(value).isoformat() if value else None
        except ValueError:
            row[key] = None
            row.setdefault("invalid_times", []).append(key)
    return row


def parse_feed(feed, now, skipped=None):
    if skipped is None:
        skipped = []
    if not isinstance(feed, dict) or set(feed) != {"success", "airport", "date", "version", "count", "data", "is_fallback"}:
        raise ValueError("Unexpected or paginated flight board")
    if (feed["airport"] != "BNK" or feed["version"] != "1.2.0"
            or feed["success"] is not True or feed["is_fallback"] is not False):
        raise ValueError("Changed or fallback feed. Flight details unknown.")
    day = datetime.strptime(string(feed["date"]), "%d/%m/%Y").date()
    if day > now.astimezone(ZONE).date():
        raise ValueError("Future flight board date")
    flights = feed["data"]
    if (not isinstance(flights, list) or type(feed["count"]) is not int
            or len(flights) != feed["count"]):
        raise ValueError("Missing or incomplete flight board")
    by_flight = {}
    for pos, entry in enumerate(flights, 1):
        try:
            # Group before reading other fields so a damaged duplicate still counts.
            direction = {"A": "arrivals", "D": "departures"}[entry["leg"]]
            number = string(entry["flight_number"])
            scheduled = timestamp(entry["scheduled_time"])
            if not day - timedelta(days=1) <= scheduled.date() <= day + timedelta(days=3):
                raise ValueError("Schedule outside expected rolling window")
            identity = (direction, flight_key(number), scheduled)
            by_flight.setdefault(identity, []).append((pos, number, entry))
        except (ValueError, KeyError, TypeError, OverflowError):
            number = entry.get("flight_number") if isinstance(entry, dict) else None
            name = number if isinstance(number, str) and number.isprintable() else "unknown flight"
            skipped.append(f"Row {pos} ({name})")
    rows = []
    for (direction, _, scheduled), group in by_flight.items():
        if len(group) > 1:
            skipped.extend(f"Row {pos} ({number}, duplicate)" for pos, number, _ in group)
            continue
        pos, number, entry = group[0]
        try:
            rows.append(flight_row(entry, direction, number, scheduled))
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(f"Row {pos} ({number})")
    if flights and not rows:
        raise ValueError("No verifiable flights. Skipped " + ", ".join(skipped))
    if rows and all(r["scheduled"][:10] < day.isoformat() for r in rows):
        raise ValueError("Stale schedule")
    return day, sorted(rows, key=lambda r: r["scheduled"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=("arrivals", "departures"))
    parser.add_argument("--date", type=date.fromisoformat, help="local scheduled date YYYY-MM-DD")
    parser.add_argument("--flight", help="full flight number including airline, accepts codeshares")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    number = flight_key(args.flight)
    if args.flight is not None and not number:
        raise InputError("Supply a flight number")
    body, _, final = nzfetch.fetch_bytes(
        URL, timeout=12, allowed_hosts={"ballinabyronairport.com.au"}, max_bytes=2_000_000,
        accept="application/json,*/*", expect_json=True,
    )
    if final.rstrip("/") != URL.rstrip("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    feed = json.loads(body.decode("utf-8"))
    now = datetime.now(timezone.utc)
    skipped = []
    day, rows = parse_feed(feed, now, skipped)
    filtered = [r for r in rows if r["direction"] == args.direction
                and (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (not number or number in map(flight_key, [r["flight"], *r["codeshares"]]))]
    missing = {"arrivals", "departures"} - {r["direction"] for r in rows}
    if not filtered and skipped:
        raise ValueError(f"No verified match. Skipped {len(skipped)}: " + ", ".join(skipped))
    if not filtered and args.direction not in missing:
        raise InputError("No matching flight on this rolling board. Status unknown.")
    meta = provenance(URL, OWNER, latest_data=day.isoformat(), retrieved_at=now.isoformat())
    notice = NOTICE
    if skipped:
        notice += f" Skipped {len(skipped)} malformed or duplicate flights: " + ", ".join(skipped)
    elif missing:
        notice += " No flights listed for " + ", ".join(sorted(missing)) + ". Check with the airline."
    for row in filtered:
        if row.get("invalid_times"):
            notice += f" {row['flight']} {row['scheduled']} unreadable times: " + ", ".join(row["invalid_times"])
    if day < now.astimezone(ZONE).date():
        notice = "Older board. Historical snapshot only. Current flight status unknown. " + notice
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, partial=True,
                warning=notice, zone="Australia/Sydney", board_count=feed["count"],
                skipped_count=len(skipped), skipped=skipped)
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Ballina Byron Gateway flight board: {exc}"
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
        print(f"{meta['total']} matches in {meta['board_count']}-flight unpaged feed. Australia/Sydney. {meta['warning']}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline_code"], ", ".join(row["locations"]), row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("operational_date", "scheduled", "estimated", "actual", "remark", "gate")))
            if row["scheduled_boarding"] or row["actual_boarding"]:
                print("  Boarding scheduled", row["scheduled_boarding"] or "–", "actual", row["actual_boarding"] or "–")
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
