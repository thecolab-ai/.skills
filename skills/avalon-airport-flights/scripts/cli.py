#!/usr/bin/env python3
"""Read Avalon Airport's displayed flight schedule."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Avalon Airport Pty Ltd"
URL = "https://avalonairport.com.au/flights/flight-schedule/"
ZONE = "Australia/Melbourne"
# Kept in the page, hidden at every screen size, until tracking stops. An alert that shows is refused in parse.
NO_TRACKING = ("Please Note Flight tracking information is temporarily unavailable. Sorry for any inconvenience, "
               "please check back soon.")
NOTICE = ("Partial board. Local AEST/AEDT, year and freshness unknown. Cached copies can disagree on times and status. "
          "The Actual column includes future times and does not confirm movement. Blank fields unknown.")
DIRECTIONS = {"arrivals": "Arriving From", "departures": "Departing To"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def cells(row, tag):
    values = re.findall(fr"<{tag}\b[^>]*>([^<>]*)</{tag}>", row)
    if len(values) != 6 or row.count("<" + tag) != 6:
        raise ValueError("Unexpected flight columns")
    return [html.unescape(v).strip() for v in values]


def nearby(label, today):
    # Compare calendar labels without assigning a source year or UTC offset.
    match = re.fullmatch(r"(\d{1,2})-([A-Z][a-z]{2}) (?:[01]\d|2[0-3]):[0-5]\d", label)
    if match:
        for i in range(-7, 3):
            day = today + timedelta(days=i)
            if day.day == int(match[1]) and MONTHS[day.month - 1] == match[2]:
                return day
    raise ValueError("Unknown format or stale flight time")


def parse(page, today):
    if ("</html>" not in page or page.count("<table") != 2 or page.count("</table>") != 2
            or re.search(r"""jet-filters-pagination|jet-listing-grid__load-more""", page, re.I)):
        raise ValueError("Incomplete or paged schedule")
    empty_page.whole_list(page, aside=(NO_TRACKING,))
    # The site keeps a disabled outage alert in both tabs.
    hidden = {"elementor-hidden-" + device for device in ("mobile", "tablet", "desktop")}
    widgets = re.findall(r'<div class="([^"]*elementor-widget-(?:alert|jet-dynamic-table))"', page)
    if (len(widgets) != 4 or page.count('role="alert"') != 2
            or sum("elementor-widget-alert" in w.split() for w in widgets) != 2):
        raise ValueError("Changed alert or table layout")
    for widget in widgets:
        classes = set(widget.split())
        if "elementor-widget-alert" in classes:
            if not hidden <= classes:
                raise ValueError("Airport alert active. Flight information unknown.")
        elif classes & hidden:
            raise ValueError("Hidden schedule")
    tables = re.findall(r'<table class="jet-dynamic-table"[^>]*>(.*?)</table>', page, re.S)
    if len(tables) != 2:
        raise ValueError("Missing flight table")
    board = {}
    for (direction, heading), table in zip(DIRECTIONS.items(), tables):
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if (not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>")
                or cells(rows[0], "th") != ["Airline", "Flight Number", heading, "Scheduled", "Actual", "Status"]):
            raise ValueError("Empty or changed flight board")
        # Words between the rows, such as an outage message, would otherwise be lost.
        if empty_page.visible(re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)):
            raise ValueError("Unread text in flight board")
        flights = []
        dates = set()
        seen = set()
        for row in rows[1:]:
            values = cells(row, "td")
            airline, flight, city, scheduled, actual, status = values
            if (not all(values[:4]) or any(v and (not v.isprintable() or "\ufffd" in v) for v in values)
                    or (flight, scheduled) in seen):
                raise ValueError("Invalid or repeated flight")
            seen.add((flight, scheduled))
            day = nearby(scheduled, today)
            dates.add(day)
            if actual and abs((nearby(actual, today) - day).days) > 1:
                raise ValueError("Actual date outside expected range")
            flights.append(dict(airline=airline, flight=flight, city=city, scheduled=scheduled,
                                actual_column=actual or None, public_status=status or None))
        if flights and min(dates) > today + timedelta(days=1):
            raise ValueError("Stale schedule")
        board[direction] = flights
    return board


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=DIRECTIONS)
    parser.add_argument("--flight", type=str.upper, help="exact flight number including airline prefix")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    zone = ZoneInfo(ZONE)
    page = nzfetch.fetch_text(URL, timeout=15, max_bytes=1_000_000, headers={"Accept-Encoding": "identity"},
                              allowed_hosts={"avalonairport.com.au"}, same_page=True)
    now = datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    flights = parse(page, today)[args.direction]
    if not flights:
        raise ValueError("The board has no rows and does not say that there are none")
    rows = [r for r in flights if args.flight is None or r["flight"] == args.flight]
    if not rows:
        raise InputError("Flight not listed in this window. Status unknown.")
    dates = list(dict.fromkeys(r["scheduled"].split()[0] for r in rows))
    meta = provenance(URL, OWNER, retrieved_at=now.isoformat())
    meta.update(total=len(rows), returned=len(rows), board_total=len(flights), partial=True, freshness_unknown=True,
                direction=args.direction, scheduled_dates=dates, zone=ZONE, warning=NOTICE, paging_complete=True)
    if all(nearby(r["scheduled"], today) < today for r in rows):
        meta["warning"] += " All returned dates precede today. This board may be out of date."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Avalon board: {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Melbourne time zone data required"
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
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['direction']} | {meta['total']} matches of {meta['board_total']} listed, unpaged. {meta['warning']}")
        for row in payload["results"]:
            print(row["flight"], row["airline"], row["city"], "| Scheduled", row["scheduled"],
                  "| Actual column", row["actual_column"] or "–", "| Status", row["public_status"] or "–")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
