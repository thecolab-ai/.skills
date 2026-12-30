#!/usr/bin/env python3
"""Read Darwin Airport's rolling arrivals and departures board."""
import argparse
import html
import json
import re
import unicodedata
import sys
from urllib.parse import urlsplit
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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def flight_key(number):
    # Keep the airline designator (including digits such as 8G) intact.
    compact = plain(number).replace(" ", "")
    return re.sub(r"^([a-z0-9]{2}|[a-z]{3})0+(?=[0-9])", r"\1", compact)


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


def optional_details(record, label, issues):
    details = {}
    for key in ("terminal", "carousel", "scheduled_boarding_time"):
        try:
            value = string(record.get(key), optional=True)
            if key == "scheduled_boarding_time" and value:
                value = timestamp(value).isoformat()
            details[key] = value
        except ValueError:
            details[key] = None
            issues.append(f"{label} {key}")
    return details


def parse_feed(feed, now, issues=None):
    if issues is None:
        issues = []
    if not isinstance(feed, dict) or set(feed) != {"flight_set"}:
        raise ValueError("Unexpected or paginated flight board")
    data = feed["flight_set"]
    if (not isinstance(data, dict) or set(data) != {"airport", "date", "flights", "time_window", "version"}
            or data["airport"] != "DRW" or data["version"] != "1.2.0" or set(data["flights"]) != {"flight"}):
        raise ValueError("Changed airport feed")
    day = datetime.strptime(string(data["date"]), "%d/%m/%Y").date()
    start, end = map(timestamp, string(data["time_window"]).split(" - "))
    # The source supplies a 50-hour window but no independent refresh timestamp.
    if (end - start != timedelta(hours=50) or end - now > timedelta(hours=48, minutes=2)
            or day != (end - timedelta(hours=48)).date()):
        raise ValueError("Future or inconsistent flight window. Status unknown.")
    if end - now < timedelta(hours=47, minutes=45):
        # Apply the rolling filter to the published window when the snapshot is old.
        now = end - timedelta(hours=48)
    flights = data["flights"]["flight"]
    if not isinstance(flights, list):
        raise ValueError("Missing or incomplete flight board")
    rows = []
    seen = set()
    skipped = []
    for index, r in enumerate(flights, 1):
        try:
            if (not isinstance(r, dict) or (r.get("codeshare_flights") is not None
                    and not isinstance(r["codeshare_flights"], list))
                    or not isinstance(r.get("locations"), list) or not r["locations"]):
                raise ValueError("Unexpected flight or codeshare format")
            direction = {"A": "arrivals", "D": "departures"}[r["leg"]]
            number = string(r["flight_number"])
            scheduled = timestamp(r["scheduled_time"])
            estimate = string(r.get("estimated_time"), optional=True)
            estimated = timestamp(estimate) if estimate else None
            identity = (direction, number, scheduled)
            if identity in seen:
                raise ValueError("Duplicate board entry")
            # Match the public table's rolling filter, including delays across midnight.
            if max(scheduled, estimated or scheduled) < now - timedelta(hours=3) or scheduled > now + timedelta(hours=48):
                continue
            rows.append(dict(direction=direction, flight=number, airline_code=string(r["airline"]),
                             codeshares=([string(v) for v in r["codeshare_flights"]]
                                         if r.get("codeshare_flights") is not None else None),
                             locations=[string(v) for v in r["locations"]],
                             scheduled=scheduled.isoformat(), estimated=estimated.isoformat() if estimated else None,
                             public_status=string(r.get("primary_remark", ""), True), gate=string(r.get("gate", ""), True),
                             **optional_details(r, f"row {index} ({number})", issues)))
            seen.add(identity)
        except (ValueError, KeyError, TypeError):
            skipped.append(index)
    if flights and not rows:
        raise ValueError("Missing direction or incomplete Darwin board")
    return day, start, end, sorted(rows, key=lambda r: r["scheduled"]), skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=("arrivals", "departures"))
    parser.add_argument("--date", type=date.fromisoformat, help="local scheduled date YYYY-MM-DD")
    parser.add_argument("--flight", help="full flight number including airline, accepts codeshares")
    parser.add_argument("--location", help="part of any listed route location, including intermediate stops")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    location = plain(args.location)
    flight = flight_key(args.flight)
    if args.location is not None and not location:
        raise InputError("Supply a location")
    if args.flight is not None and not flight:
        raise InputError("Supply a flight number")
    body, _, final = nzfetch.fetch_bytes(URL, timeout=12, allowed_hosts={"www.darwinairport.com.au"}, max_bytes=2_000_000,
                                          accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(URL), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Unexpected redirect away from the requested source")
    feed = json.loads(body.decode("utf-8"))
    now = datetime.now(timezone.utc)
    issues = []
    day, start, end, rows, skipped = parse_feed(feed, now, issues)
    warning = NOTICE
    if issues:
        warning += " Unreadable optional fields shown as unknown: " + ", ".join(issues) + "."
    if end - now < timedelta(hours=47, minutes=45):
        warning += " Stale flight window, over 15 minutes behind. Showing the published snapshot. Current status unknown."
    if skipped:
        labels = []
        for index in skipped:
            record = feed["flight_set"]["flights"]["flight"][index - 1]
            name = record.get("flight_number") if isinstance(record, dict) else None
            labels.append(f"{index} ({name})" if isinstance(name, str) and name.isprintable() else str(index))
        warning += f" Skipped {len(skipped)} unreadable or duplicate board rows: " + ", ".join(labels) + "."
    unknown = [r["flight"] for r in rows if r["codeshares"] is None]
    if unknown:
        warning += " Codeshare search incomplete. Codeshares unknown for " + ", ".join(unknown) + "."
    candidates = [r for r in rows if r["direction"] == args.direction
                  and any(location in plain(stop) for stop in r["locations"])
                  and (args.date is None or r["scheduled"][:10] == args.date.isoformat())]
    filtered = [r for r in candidates
                if not flight or any(flight_key(n) == flight for n in [r["flight"], *(r["codeshares"] or [])])]
    directions = {r["direction"] for r in rows}
    missing = sorted({"arrivals", "departures"} - directions)
    if not filtered and (skipped or (args.flight and any(r["codeshares"] is None for r in candidates))):
        raise ValueError("Cannot rule out matches in incomplete flight data. " + warning)
    if missing:
        warning += " No " + " or ".join(missing) + " listed in readable rows. Flight status unknown."
    if not filtered and args.direction not in missing:
        raise InputError("No matching flight on this rolling board. Status unknown. " + warning)
    meta = provenance(URL, OWNER, latest_data=day.isoformat(), retrieved_at=now.isoformat())
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, partial=True,
                skipped_rows=skipped, skipped_count=len(skipped), warning=warning,
                zone="Australia/Darwin", window_start=start.isoformat(), window_end=end.isoformat())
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
        print(f"{meta['total']} matches in unpaged feed. Australia/Darwin. {meta['warning']}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline_code"], ", ".join(row["locations"]), row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("scheduled", "estimated", "gate")))
            for key, label in (("terminal", "Terminal"), ("carousel", "Carousel"),
                               ("scheduled_boarding_time", "Scheduled boarding")):
                if row[key]:
                    print("  " + label, row[key])
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
