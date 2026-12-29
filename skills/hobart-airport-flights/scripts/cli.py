#!/usr/bin/env python3
"""Read Hobart Airport's rolling arrivals and departures board."""
import argparse
from collections import defaultdict
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://hobartairport.com.au/wp-json/hba/v1/timetable/"
OWNER = "Hobart International Airport"
NOTICE = "Partial rolling board only. Blank status, gate or belt means unknown. Estimates may change."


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


def timestamp(value, zone):
    dt = datetime.fromisoformat(string(value))
    if dt.tzinfo is None or dt.utcoffset() != dt.astimezone(zone).utcoffset():
        raise ValueError("Expected Tasmania local timestamp with correct offset")
    return dt


def unique_fields(pairs):
    fields = dict(pairs)
    # A malformed object must stay distinct from JSON null even inside a nullable field.
    return fields if len(fields) == len(pairs) else object()


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def flight_key(value):
    return plain(value).replace(" ", "")


def flight_row(r, direction, key, zone):
    if not isinstance(r, dict) or not isinstance(r.get("codeshare_flights"), list):
        raise ValueError("Unexpected flight or codeshare format")
    scheduled = timestamp(r["scheduled_time"], zone)
    estimated = timestamp(r["estimated_time"], zone) if r.get("estimated_time") not in (None, "") else None
    row = dict(direction=direction, flight=string(r["flight_number"]), airline=string(r["airline"]),
               codeshares=[string(v) for v in r["codeshare_flights"]], port=string(r[key]),
               scheduled=scheduled.isoformat(), estimated=estimated.isoformat() if estimated else None,
               public_status=string(r.get("status"), True), gate=string(r.get("gate"), True),
               baggage=string(r.get("carousel"), True) if direction == "arrivals" else None)
    try:
        row["airline_code"] = string(r.get("airline_code"), True)
    except ValueError:
        row["airline_code"] = None
        row["airline_code_unreadable"] = True
    return row


def parse_feed(feed, now, skipped=None):
    if not isinstance(feed, dict) or set(feed) != {"arrivals", "departures", "last_refresh"}:
        raise ValueError("Unexpected or paginated flight board")
    zone = ZoneInfo("Australia/Hobart")
    refresh = timestamp(feed["last_refresh"], zone)
    if now - refresh < timedelta(minutes=-2):
        raise ValueError("Future-dated flight board. Status unknown.")
    rows = []
    if skipped is None:
        skipped = []
    for direction, key in (("arrivals", "from"), ("departures", "to")):
        if not isinstance(feed[direction], list):
            raise ValueError("Incomplete Hobart flight board")
        for pos, r in enumerate(feed[direction], 1):
            try:
                rows.append(flight_row(r, direction, key, zone))
            except (KeyError, ValueError, TypeError, OverflowError):
                number = r.get("flight_number") if isinstance(r, dict) else None
                label = number if isinstance(number, str) and number.isalnum() else "unknown flight"
                skipped.append(f"{direction} row {pos} ({label})")
    # Status and codeshare filters can hide a conflicting entry on the same board.
    groups = defaultdict(list)
    for row in rows:
        groups[row["direction"], flight_key(row["flight"]), row["scheduled"]].append(row)
    fields = ("airline", "airline_code", "codeshares", "port", "estimated", "public_status", "gate", "baggage")
    for group in groups.values():
        if len(group) == 1:
            group[0]["same_flight_time_rows"] = 1
            continue
        differences = [k for k in fields if any(other[k] != group[0][k] for other in group[1:])]
        for row in group:
            row["same_flight_time_rows"] = len(group)
            if differences:
                row["differing_fields"] = differences
    return sorted(rows, key=lambda r: r["scheduled"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=("arrivals", "departures"))
    parser.add_argument("--date", type=date.fromisoformat, help="local scheduled date YYYY-MM-DD")
    parser.add_argument("--flight", help="full flight number including airline, accepts codeshares")
    parser.add_argument("--port", help="origin or destination as listed, e.g. Auckland")
    parser.add_argument("--status", help="listed status, e.g. Cancelled")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if any(v is not None and not plain(v) for v in (args.flight, args.port, args.status)):
        raise InputError("Supply a non-empty flight, port or status")
    flight, port, status = flight_key(args.flight), plain(args.port), plain(args.status)
    raw, _, final = nzfetch.fetch_bytes(URL, timeout=12, allowed_hosts={"hobartairport.com.au"},
                                        max_bytes=2_000_000, accept="application/json,*/*", expect_json=True)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirect changed the requested timetable URL")
    feed = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    now = datetime.now(timezone.utc)
    skipped = []
    rows = parse_feed(feed, now, skipped)
    selected = [r for r in rows if r["direction"] == args.direction]
    filtered = [r for r in selected
                if (args.date is None or r["scheduled"][:10] == args.date.isoformat())
                and (not port or port == plain(r["port"]))
                and (not status or status == plain(r["public_status"]))
                and (not flight or flight == flight_key(r["flight"]) or flight in map(flight_key, r["codeshares"]))]
    meta = provenance(URL, OWNER, latest_data=feed["last_refresh"], retrieved_at=now.isoformat())
    warning = NOTICE
    if skipped:
        warning += f" Skipped {len(skipped)} unreadable rows: " + ", ".join(skipped) + "."
    if any(r.get("airline_code_unreadable") for r in filtered):
        warning += " Unreadable airline code on a matching flight. Code unknown."
    if now - datetime.fromisoformat(feed["last_refresh"]) > timedelta(minutes=15):
        warning += " Stale board, refreshed over 15 minutes ago. Current status unknown."
    for direction in ("arrivals", "departures"):
        if not feed[direction]:
            warning += f" {direction.title()} — no flights listed. Flight status unknown."
    if selected and max(r["scheduled"][:10] for r in selected) < now.astimezone(ZoneInfo("Australia/Hobart")).date().isoformat():
        warning += " Only historical flights listed. Current status unknown."
    if any(r["same_flight_time_rows"] > 1 for r in filtered):
        warning += (" Some flight numbers repeat at the same scheduled time. Details may differ."
                    " Counts refer to matching board rows, not distinct flights.")
        differences = sorted({k for r in filtered for k in r.get("differing_fields", [])})
        if differences:
            warning += " Repeated entries differ before filtering on " + ", ".join(differences) + "."
    meta.update(total=len(filtered), paging_complete=True, partial=True, warning=warning, zone="Australia/Hobart")
    meta.update(skipped=skipped, skipped_count=len(skipped))
    if not filtered and feed[args.direction]:
        if not selected or len(selected) != len(feed[args.direction]):
            return error_envelope(6, f"Cannot verify {args.direction}. {warning}", meta)
        return error_envelope(2, "No matching flight on this rolling board. Status unknown. " + warning, meta)
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Hobart flight board: {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Hobart time zone data required"
        elif isinstance(exc, InputError):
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
        print(f"{OWNER} | {URL} | refreshed {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matches in unpaged feed. Australia/Hobart. {meta['warning']}")
        for row in payload["results"]:
            print(row["direction"], row["flight"], row["airline"], row["airline_code"] or "",
                  row["port"], row["public_status"] or "status unknown")
            print("  " + " | ".join(f"{k} {row[k] or '–'}" for k in ("scheduled", "estimated", "gate", "baggage")))
            if row["same_flight_time_rows"] > 1:
                print("  Board entries with this flight and time:", row["same_flight_time_rows"])
                if row.get("differing_fields"):
                    print("  Differing fields:", ", ".join(row["differing_fields"]))
            if row["codeshares"]:
                print("  Codeshares", ", ".join(row["codeshares"]))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
