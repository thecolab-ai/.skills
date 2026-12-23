#!/usr/bin/env python3
"""Read Rockhampton Airport's displayed flight schedule."""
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
import nzfetch  # noqa: E402

OWNER = "Rockhampton Airport"
URL = "https://www.rockhamptonairport.com.au/"
ZONE = "Australia/Brisbane"
NOTICE = ("Partial board, local AEST (UTC+10). Refresh time and current status unknown. "
          "Estimates are not actual times. Blank fields unknown.")
DIRECTIONS = {"arrivals": "Arriving From", "departures": "Destination"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(page, today):
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete or paged board")
    tables = re.findall(r'<h3>(Arrivals|Departures)</h3><table class="sc-responsive-table">(.*?)</table>',
                        page, re.S)
    if len(tables) != 4 or tables[:2] != tables[2:] or page.count("<table") != 4:
        raise ValueError("Missing or inconsistent board copies")
    board = {}
    for direction, body in tables[:2]:
        key = direction.lower()
        head, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
        headers = [c.strip() for c in re.findall(r"<th\b[^>]*>([^<>]*)</th>", head)]
        if (headers != ["Airline", "Flight No", DIRECTIONS[key], "Scheduled Time", "Estimated Time", "Status"]
                or key in board or not rows or body.count("<tr") != len(rows) + 1
                or body.count("</tr>") != len(rows) + 1):
            raise ValueError("Empty or changed flight board")
        flights, dates, seen = [], set(), set()
        for row in rows:
            airline, = re.findall(r'<img [^>]*alt="([^"]*)"[^>]*/>', row)
            cells = re.findall(r"<td\b[^>]*><span(?:>([^<>]*)</span>|\s*/>)</td>", row)
            if len(cells) != 5:
                raise ValueError("Missing or changed flight cells")
            values = [html.unescape(v).strip() for v in cells]
            flight, airport, scheduled, estimate, status = values
            if (not re.fullmatch(r"[A-Z0-9]{2,3}[0-9]{1,4}[A-Z]?", flight)
                    or not re.fullmatch("[A-Z]{3}", airport) or row.count("<td") != 6
                    or any(v and (not v.isprintable() or "\ufffd" in v) for v in [airline, *values])
                    or (flight, scheduled) in seen):
                raise ValueError("Invalid or repeated flight")
            seen.add((flight, scheduled))
            fmt = "%d/%m/%Y %I:%M:%S %p"
            planned = datetime.strptime(scheduled, fmt)
            expected = datetime.strptime(estimate, fmt) if estimate else None
            if (abs((planned.date() - today).days) > 1
                    or expected and abs(expected - planned) > timedelta(days=1)):
                raise ValueError("Flight outside board window")
            dates.add(planned.date())
            flights.append(dict(airline=html.unescape(airline).strip() or None, flight=flight,
                                airport=airport, scheduled=planned.isoformat(),
                                estimated=expected.isoformat() if expected else None,
                                public_status=status or None))
        if today not in dates:
            raise ValueError("No current local schedule date. Refresh unknown.")
        board[key] = flights
    return board


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=DIRECTIONS)
    parser.add_argument("--flight", type=str.upper, help="exact flight number including airline prefix")
    parser.add_argument("--airport", type=str.upper, help="exact origin or destination code")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    zone = ZoneInfo(ZONE)
    page = nzfetch.fetch_text(URL, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.rockhamptonairport.com.au"})
    now = datetime.now(timezone.utc)
    flights = parse(page, now.astimezone(zone).date())[args.direction]
    rows = [r for r in flights if (args.flight is None or r["flight"] == args.flight)
            and (args.airport is None or r["airport"] == args.airport)]
    if not rows:
        raise InputError("No matching flight listed. Status unknown.")
    dates = sorted({r["scheduled"][:10] for r in rows})
    meta = provenance(URL, OWNER, retrieved_at=now.isoformat(), latest_data=dates[-1])
    meta.update(total=len(rows), returned=len(rows), board_total=len(flights), partial=True, freshness_unknown=True,
                direction=args.direction, scheduled_dates=dates, zone=ZONE, warning=NOTICE, paging_complete=True)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Rockhampton board: {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Brisbane time zone data required"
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
        print(f"{meta['direction']} | {meta['total']} matches of {meta['board_total']} listed, unpaged. {NOTICE}")
        for row in payload["results"]:
            print(row["flight"], row["airline"] or "–", row["airport"], "| Scheduled", row["scheduled"],
                  "| Estimated", row["estimated"] or "–", "| Status", row["public_status"] or "–")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
