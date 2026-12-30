#!/usr/bin/env python3
"""Read Coffs Harbour Airport's rolling arrivals and departures board."""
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

URL = "https://www.coffsharbourairport.com.au/flights.php"
OWNER = "Coffs Harbour Airport"
ZONE = ZoneInfo("Australia/Sydney")
NOTICE = ("Partial rolling board only. Refresh time unknown. Missing remarks, estimates, gates and carousels mean unknown. "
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


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return json.loads(body.decode("utf-8-sig"))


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


def flight_row(r, start, end):
    if (not isinstance(r, dict) or not isinstance(r.get("codeshare_flights", []), list)
            or not isinstance(r.get("locations"), list) or not r["locations"]):
        raise ValueError("Unexpected flight or codeshare format")
    direction = {"A": "arrivals", "D": "departures"}[r["leg"]]
    number = string(r["flight_number"])
    scheduled = timestamp(r["scheduled_time"])
    estimated = timestamp(r["estimated_time"]) if r.get("estimated_time") not in (None, "") else None
    operational = datetime.strptime(string(r["operational_date"]), "%d/%m/%Y").date()
    if not any(t is not None and start <= t <= end for t in (scheduled, estimated)):
        raise ValueError("Schedule outside expected rolling window")
    boarding = None
    if r.get("scheduled_boarding_time") not in (None, ""):
        try:
            boarding = timestamp(r["scheduled_boarding_time"])
        except ValueError:
            # An unreadable optional boarding time does not invalidate the schedule.
            pass
    return dict(direction=direction, flight=number, airline_code=string(r["airline"]),
                codeshares=[string(v) for v in r.get("codeshare_flights", [])],
                locations=[string(v) for v in r["locations"]],
                operational_date=operational.isoformat(),
                scheduled=scheduled.isoformat(), estimated=estimated.isoformat() if estimated else None,
                scheduled_boarding_time=boarding.isoformat() if boarding else None,
                carousel=string(r.get("carousel", ""), True),
                remark=string(r.get("primary_remark", ""), True),
                gate=string(r.get("gate", ""), True))


def flight_key(number):
    return plain(number).replace(" ", "")


def parse_feed(feed, now, skipped=None):
    if skipped is None:
        skipped = []
    if not isinstance(feed, dict) or set(feed) != {"flight_set"}:
        raise ValueError("Unexpected or paginated flight board")
    board = feed["flight_set"]
    if (not isinstance(board, dict) or set(board) != {"airport", "date", "flights", "time_window", "version"}
            or board["airport"] != "CFS" or board["version"] != "1.2.0"):
        raise ValueError("Unexpected board or version")
    day = datetime.strptime(string(board["date"]), "%d/%m/%Y").date()
    local = now.astimezone(ZONE).replace(tzinfo=None)
    start, end = map(timestamp, string(board["time_window"]).split(" - "))
    if (day > local.date() or start > local or not start.date() <= day <= end.date()
            or end - start > timedelta(days=1)):
        raise ValueError("Unexpected CFS flight window")
    group = board["flights"]
    if not isinstance(group, dict) or set(group) != {"flight"}:
        raise ValueError("Unknown board structure")
    flights = group["flight"]
    if not isinstance(flights, list):
        raise ValueError("Invalid flight list")
    entries, conflicts = {}, set()
    for position, flight in enumerate(flights, 1):
        try:
            row = flight_row(flight, start, end)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            number = flight.get("flight_number") if isinstance(flight, dict) else None
            skipped.append(dict(position=position, flight=number if isinstance(number, str) else None,
                                reason=str(exc)))
            continue
        identity = (row["direction"], flight_key(row["flight"]), row["scheduled"])
        if identity in entries:
            first_pos, first = entries[identity]
            if first != dict(row, flight=first["flight"]) and identity not in conflicts:
                conflicts.add(identity)
                skipped.append(dict(position=first_pos, flight=first["flight"], reason="Conflicting flight"))
            skipped.append(dict(position=position, flight=row["flight"], reason="Repeated or conflicting flight"))
        else:
            entries[identity] = (position, row)
    rows = [row for key, (_, row) in entries.items() if key not in conflicts]
    skipped.sort(key=lambda item: item["position"])
    if flights and not rows:
        raise ValueError("No verifiable flights")
    if rows and all(r["scheduled"][:10] < day.isoformat() for r in rows):
        raise ValueError("Stale schedule")
    return day, board["time_window"], sorted(rows, key=lambda r: r["scheduled"])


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
    feed = fetch_json(URL, timeout=12, allowed_hosts={"www.coffsharbourairport.com.au"}, max_bytes=2_000_000)
    now = datetime.now(timezone.utc)
    skipped = []
    meta = provenance(URL, OWNER, retrieved_at=now.isoformat())
    try:
        day, window, rows = parse_feed(feed, now, skipped)
    except ValueError as exc:
        meta.update(skipped_count=len(skipped), skipped=skipped)
        return error_envelope(6, f"Unexpected Coffs Harbour flight board: {exc}", meta)
    filtered = [r for r in rows if r["direction"] == args.direction
                and (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (not number or any(number == flight_key(v) for v in [r["flight"], *r["codeshares"]]))]
    directions = {r["direction"] for r in rows}
    meta.update(latest_data=day.isoformat(), skipped_count=len(skipped), skipped=skipped)
    local = now.astimezone(ZONE).replace(tzinfo=None)
    start, end = map(timestamp, window.split(" - "))
    notice = NOTICE
    for direction in ("arrivals", "departures"):
        if direction not in directions and not skipped:
            notice += f" No {direction} listed. Flight status unknown."
    if day < local.date() or local > end or local - start > timedelta(hours=2):
        notice = "Older board. Historical snapshot only. Current flight status unknown. " + notice
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, partial=True,
                warning=notice, zone="Australia/Sydney", board_count=len(rows) + len(skipped), time_window=window)
    if not filtered and skipped:
        return error_envelope(6, "No verified match on damaged board. Flight status unknown.", meta)
    if not filtered and args.direction in directions:
        return error_envelope(2, "No matching flight on this rolling board. Status unknown.", meta)
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Coffs Harbour flight board: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" not in argv and payload["meta"].get("skipped"):
        print("Skipped", payload["meta"]["skipped_count"], "board entries", *payload["meta"]["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print("Time window", meta["time_window"])
        print(f"{meta['total']} matches in {meta['board_count']}-flight unpaged feed. Australia/Sydney. {meta['warning']}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline_code"], ", ".join(row["locations"]), row["remark"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("operational_date", "scheduled", "estimated", "scheduled_boarding_time", "gate", "carousel")))
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
