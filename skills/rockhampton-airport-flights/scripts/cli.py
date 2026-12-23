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


def parse_flight(row, today):
    airline, = re.findall(r'<img [^>]*alt="([^"]*)"[^>]*/>', row)
    cells = re.findall(r"<td\b[^>]*><span(?:>([^<>]*)</span>|\s*/>)</td>", row)
    if len(cells) != 5:
        raise ValueError("Missing or changed flight cells")
    values = [html.unescape(v).strip() for v in cells]
    flight, airport, scheduled, estimate, status = values
    if (not re.fullmatch(r"[A-Z0-9]{2,3}[0-9]{1,4}[A-Z]?", flight)
            or not re.fullmatch("[A-Z]{3}", airport) or row.count("<td") != 6
            or any(v and (not v.isprintable() or "\ufffd" in v) for v in [airline, *values])):
        raise ValueError("Invalid flight")
    fmt = "%d/%m/%Y %I:%M:%S %p"
    planned = datetime.strptime(scheduled, fmt)
    expected = datetime.strptime(estimate, fmt) if estimate else None
    if (abs((planned.date() - today).days) > 1
            or expected and abs(expected - planned) > timedelta(days=1)):
        raise ValueError("Flight outside board window")
    return dict(airline=html.unescape(airline).strip() or None, flight=flight,
                airport=airport, scheduled=planned.isoformat(),
                estimated=expected.isoformat() if expected else None,
                public_status=status or None)


def parse(page, today):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next(?=[\s>]))""", page, re.I):
        raise ValueError("Incomplete or paged board")
    tables = re.findall(r'<h3>(Arrivals|Departures)</h3><table class="sc-responsive-table">(.*?)</table>',
                        page, re.S)
    if len(tables) != 4 or tables[:2] != tables[2:] or page.count("<table") != 4:
        raise ValueError("Missing or inconsistent board copies")
    board, skipped = {}, {}
    for direction, body in tables[:2]:
        key = direction.lower()
        head, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
        headers = [c.strip() for c in re.findall(r"<th\b[^>]*>([^<>]*)</th>", head)]
        if (headers != ["Airline", "Flight No", DIRECTIONS[key], "Scheduled Time", "Estimated Time", "Status"]
                or key in board or not rows or body.count("<tr") != len(rows) + 1
                or body.count("</tr>") != len(rows) + 1):
            raise ValueError("Empty or changed flight board")
        flights, seen = [], set()
        skipped[key] = []
        for position, row in enumerate(rows, 1):
            try:
                flight = parse_flight(row, today)
            except ValueError:
                skipped[key].append(position)
                continue
            identity = (flight["flight"], flight["scheduled"])
            if identity in seen:
                skipped[key].append(position)
                continue
            seen.add(identity)
            flights.append(flight)
        board[key] = flights
    return board, skipped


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
    today = now.astimezone(zone).date()
    board, skipped = parse(page, today)
    flights = board[args.direction]
    if not any(r["scheduled"][:10] == today.isoformat() for r in flights):
        raise ValueError("No verified current local schedule date. Refresh unknown.")
    rows = [r for r in flights if (args.flight is None or r["flight"] == args.flight)
            and (args.airport is None or r["airport"] == args.airport)]
    if not rows and skipped[args.direction]:
        raise ValueError("No verified match. Skipped flights may match the filters.")
    if not rows:
        raise InputError("No matching flight listed. Status unknown.")
    dates = sorted({r["scheduled"][:10] for r in rows})
    meta = provenance(URL, OWNER, retrieved_at=now.isoformat(), latest_data=dates[-1])
    warning = NOTICE
    for direction, positions in skipped.items():
        if positions:
            unit = "row" if len(positions) == 1 else "rows"
            warning += f" Skipped {len(positions)} unverified {unit} in {direction} at {positions}."
    meta.update(total=len(rows), returned=len(rows), board_total=len(flights) + len(skipped[args.direction]),
                partial=True, freshness_unknown=True, skipped_rows=skipped, skipped_count=sum(map(len, skipped.values())),
                direction=args.direction, scheduled_dates=dates, zone=ZONE, warning=warning, paging_complete=True)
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
        print(f"{meta['direction']} | {meta['total']} matches of {meta['board_total']} listed, unpaged. {meta['warning']}")
        for row in payload["results"]:
            print(row["flight"], row["airline"] or "–", row["airport"], "| Scheduled", row["scheduled"],
                  "| Estimated", row["estimated"] or "–", "| Status", row["public_status"] or "–")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
