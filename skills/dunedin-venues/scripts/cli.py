#!/usr/bin/env python3
"""Read the public Dunedin Venues event calendar for private, non-commercial use."""
import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://dunedinvenues.co.nz/events"
PUBLISHER = "Dunedin Venues Management Limited"
TERMS = "No public or commercial use of website material. https://dunedinvenues.co.nz/terms-of-use"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def calendar_data(page):
    # The calendar's JSON can span multiple Next.js script elements.
    chunks = re.findall(r'<script>self\.__next_f\.push\((\[1,.*?\])\)</script>', page, re.S)
    payload = "".join(json.loads(chunk)[1] for chunk in chunks)
    marker = '"events":'
    if payload.count(marker) != 1 or "</html>" not in page:
        raise ValueError("Missing or incomplete Dunedin Venues calendar")
    events, end = json.JSONDecoder().raw_decode(payload, payload.index(marker) + len(marker))
    if not isinstance(events, list) or not events:
        raise ValueError("No verifiable event listings")
    if not payload.startswith(',"featuredEvent":null}', end):
        raise ValueError("Additional calendar fields or featured event need review")
    if re.search(r'rel="next"|>\s*Load more\b|href="/events\?[^"]*page=', page, re.I):
        raise ValueError("Calendar now has additional pages")
    return events


def field(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip() or value.startswith("$"):
        raise ValueError("Missing or unresolved event field: " + key)
    return value.strip()


def parse_calendar(page, today):
    rows = []
    paths = set()
    for event in calendar_data(page):
        if not isinstance(event, dict) or event.get("_type") != "event":
            raise ValueError("Unexpected entry in calendar")
        path = field(event, "slug")
        if not re.fullmatch(r"/events/[a-z0-9-]+", path) or path in paths:
            raise ValueError("Invalid or repeated event URL")
        paths.add(path)
        dates = event.get("eventDates")
        if not isinstance(dates, list) or not dates:
            raise ValueError("Event dates unavailable")
        for session in dates:
            if not isinstance(session, dict) or not {"startTime", "endTime"} <= session.keys():
                raise ValueError("Unexpected event time fields")
            day = date.fromisoformat(field(session, "date"))
            start = field(session, "startTime") if session["startTime"] is not None else None
            end = field(session, "endTime") if session["endTime"] is not None else None
            rows.append(dict(title=field(event, "title"), venue=field(event, "location"),
                             category=field(event, "category"), event_status=field(event, "eventStatus"),
                             date=day.isoformat(), start=start, end=end, date_passed=day < today,
                             event_url=urljoin(URL, path)))
    cards = set(re.findall(r'<a\b[^>]*\bhref="(/events/[^"]+)"', page))
    if cards != paths:
        raise ValueError("Calendar data and visible event links disagree")
    if all(row["date_passed"] for row in rows):
        raise ValueError("Stale calendar: all listed dates have passed")
    return sorted(rows, key=lambda row: row["date"])


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    events = parser.add_subparsers(required=True).add_parser("events", allow_abbrev=False)
    events.add_argument("--venue", help="Exact venue name or slug from the calendar")
    events.add_argument("--date", type=date.fromisoformat, help="Local date YYYY-MM-DD")
    events.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    today = datetime.now(NZ).date()
    if args.date and args.date < today:
        raise InputError("The events calendar does not cover past dates")
    page = nzfetch.fetch_text(URL, allowed_hosts={"dunedinvenues.co.nz"}, timeout=10, max_bytes=4_000_000)
    rows = parse_calendar(page, today)
    venues = sorted({row["venue"] for row in rows})
    selected = rows
    if args.venue is not None:
        key = "-".join(args.venue.lower().split())
        if key not in venues:
            raise InputError("Venue absent from the calendar. Listed venues: " + ", ".join(venues))
        selected = [row for row in selected if row["venue"] == key]
    if args.date:
        selected = [row for row in selected if row["date"] == args.date.isoformat()]
    warnings = ["Published listings only. Event status does not establish ticket availability."]
    if not selected:
        warnings.append("No matching date listed. Further events may be announced.")
    if any(row["date_passed"] for row in selected):
        warnings.append("The calendar still lists past dates. Check date_passed.")
    meta = provenance(URL, PUBLISHER, licence=TERMS)
    meta.update(timezone="Pacific/Auckland", venues=venues, total_events=len({r["event_url"] for r in rows}),
                total_sessions=len(rows), matched_sessions=len(selected), complete=True, warnings=warnings)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (InputError, nzfetch.FetchError, ValueError, RecursionError, TypeError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, str(exc), provenance(URL, PUBLISHER, licence=TERMS),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{PUBLISHER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['matched_sessions']} of {meta['total_sessions']} listed sessions (Pacific/Auckland)")
        for warning in meta["warnings"]:
            print(warning)
        for row in payload["results"]:
            time = row["start"] or "time unknown"
            if row["end"]:
                time += " to " + row["end"]
            print(f"{row['date']} {time} | {row['title']} | {row['venue']} | {row['event_status']}")
            print(row["event_url"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
