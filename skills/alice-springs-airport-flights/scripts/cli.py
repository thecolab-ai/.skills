#!/usr/bin/env python3
"""Read Alice Springs Airport's rolling arrivals and departures board."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.alicespringsairport.com.au/api/flights"
OWNER = "Alice Springs Airport"
ZONE = timezone(timedelta(hours=9, minutes=30))
NOTICE = ("Partial rolling board only. Refresh time unknown. Blank status, gate or estimate means unknown. "
          "Estimates may change.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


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
    return datetime.strptime(string(value), "%d/%m/%Y %H:%M:%S").replace(tzinfo=ZONE)


def flight_id(value):
    return plain(value).replace(" ", "")


def parse_feed(feed, now, skipped=None, unreadable=None):
    if skipped is None:
        skipped = []
    if unreadable is None:
        unreadable = []
    if not isinstance(feed, dict) or set(feed) != {"flight_set"}:
        raise ValueError("Unexpected or paginated flight board")
    data = feed["flight_set"]
    if (not isinstance(data, dict) or set(data) != {"airport", "date", "flights", "time_window", "version"}
            or data["airport"] != "ASP" or data["version"] != "1.1.0" or set(data["flights"]) != {"flight"}):
        raise ValueError("Changed airport feed")
    day = datetime.strptime(string(data["date"]), "%d/%m/%Y").date()
    start, end = map(timestamp, string(data["time_window"]).split(" - "))
    # The source supplies a 50-hour window but no independent refresh timestamp.
    if (end - start != timedelta(hours=50) or end - now > timedelta(hours=48, minutes=2)
            or day != (end - timedelta(hours=48)).date()):
        raise ValueError("Future or inconsistent flight window. Status unknown.")
    flights = data["flights"]["flight"]
    if not isinstance(flights, list) or not flights:
        raise ValueError("Missing or incomplete flight board")
    rows = []
    seen = set()
    for index, r in enumerate(flights, 1):
        label = f"row {index}"
        try:
            if not isinstance(r, dict):
                raise ValueError("Invalid flight")
            number = string(r["flight_number"])
            label += " " + number
            if (not isinstance(r.get("codeshare_flights", []), list)
                    or not isinstance(r.get("locations"), list) or not r["locations"]):
                raise ValueError("Unexpected flight or codeshare format")
            direction = {"A": "arrivals", "D": "departures"}[r["leg"]]
            scheduled = timestamp(r["scheduled_time"])
            estimate = string(r.get("estimated_time", ""), optional=True)
            estimated = timestamp(estimate) if estimate else None
            identity = (direction, flight_id(number), scheduled)
            if identity in seen:
                raise ValueError("Duplicate board entry")
            row = dict(direction=direction, flight=number, airline_code=string(r["airline"]),
                       codeshares=[string(v) for v in r.get("codeshare_flights", [])],
                       locations=[string(v) for v in r["locations"]],
                       scheduled=scheduled.isoformat(), estimated=estimated.isoformat() if estimated else None,
                       public_status=string(r.get("primary_remark", ""), True), gate=string(r.get("gate", ""), True))
            for key in ("terminal", "carousel", "aircraft_type"):
                value = r.get(key)
                if type(value) is int and value >= 0:
                    value = str(value)
                try:
                    row[key] = string(value, True)
                except ValueError:
                    row[key] = None
                    unreadable.append(f"{label} {key}")
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(label)
            continue
        seen.add(identity)
        rows.append(row)
    if not rows:
        raise ValueError("No readable flights. Skipped " + ", ".join(skipped))
    return day, start, end, sorted(rows, key=lambda r: r["scheduled"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=("arrivals", "departures"))
    parser.add_argument("--date", type=date.fromisoformat, help="local scheduled date YYYY-MM-DD")
    parser.add_argument("--flight", help="full flight number or codeshare, spaces and dashes optional")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    flight = flight_id(args.flight)
    if args.flight is not None and not flight:
        raise InputError("Provide a full flight number")
    body, _, final = nzfetch.fetch_bytes(URL, timeout=12, allowed_hosts={"www.alicespringsairport.com.au"},
                                        expect_json=True, accept="application/json,*/*", max_bytes=2_000_000)
    if final != URL:
        raise ValueError("Redirected flight board")
    feed = json.loads(body.decode("utf-8"))
    now = datetime.now(timezone.utc)
    skipped = []
    unreadable = []
    day, start, end, rows = parse_feed(feed, now, skipped, unreadable)
    filtered = [r for r in rows if r["direction"] == args.direction
                and (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (args.flight is None or flight in map(flight_id, [r["flight"], *r["codeshares"]]))]
    missing = {"departures", "arrivals"} - {r["direction"] for r in rows}
    if not filtered and skipped:
        raise ValueError(f"Cannot verify matches. Skipped {len(skipped)} flights including " + ", ".join(skipped))
    if args.direction in missing:
        raise ValueError("Requested flight direction missing from the board")
    if not filtered:
        raise InputError("No matching flight on this rolling board. Status unknown.")
    meta = provenance(URL, OWNER, latest_data=day.isoformat(), retrieved_at=now.isoformat())
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, partial=True,
                warning=NOTICE + (" Stale board, over 15 minutes behind. Current flight status unknown."
                                if end - now < timedelta(hours=47, minutes=45) else ""), zone="Australia/Darwin", window_start=start.isoformat(), window_end=end.isoformat())
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped))
        meta["warning"] += f" Skipped {len(skipped)} flight rows including " + ", ".join(skipped) + "."
    if unreadable:
        meta["warning"] += " Unreadable optional fields are unknown. " + ", ".join(unreadable) + "."
    for direction in sorted(missing):
        meta["warning"] += f" No {direction} listed. Flight status unknown."
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Alice Springs flight board: {exc}"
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
        print(f"{meta['total']} matches in unpaged feed. Australia/Darwin. {meta['warning']}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline_code"], ", ".join(row["locations"]), row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("scheduled", "estimated", "gate")))
            extra = [f"{k.replace('_', ' ')} {row[k]}" for k in ("terminal", "carousel", "aircraft_type") if row[k]]
            if extra:
                print("  " + " | ".join(extra))
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
