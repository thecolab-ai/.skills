#!/usr/bin/env python3
"""Read the flight tables on the Karratha Airport homepage."""
import argparse
from datetime import date, datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "City of Karratha"
URL = "https://airport.karratha.wa.gov.au/"
ZONE = "Australia/Perth"
WARNING = ("Homepage snapshot only. The separate flight information page can differ. Refresh time, "
           "coverage, date year and blank fields unknown. DD/MM, assumed Karratha AWST (UTC+8). "
           "Estimates have no separate date. Current operation unconfirmed.")
TIME = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
FLIGHT = r"[A-Z0-9]{2,3}[0-9]{1,4}[A-Z]?"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def flights(table, action, today):
    arrival = action == "arrivals"
    leg = "a" if arrival else "d"
    port = "Origin" if arrival else "Destination"
    expected = ["flight", "from" if arrival else "origin", "date", "sch", "est", "status", "gate"]
    rows = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError(f"Missing or incomplete {action}")
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0][1], re.S)]
    if headers != ["", "Flight", port, "Date", "Time", "Estm", "Status", "Gate"]:
        raise ValueError("Changed Karratha board columns")
    seen = set()
    results = []
    for attrs, row in rows[1:]:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if (len(cells) != 8 or row.count("<td") != 8 or row.count("</td>") != 8
                or "flight-item" not in attrs or f"ctype-{leg} " not in attrs
                or re.findall(r'<div class="([^"]+)">', row) != expected):
            raise ValueError("Incomplete or misplaced flight row")
        flight, city, day, scheduled, estimate, state, gate = map(clean, cells[1:])
        number = flight.replace(" ", "")
        key = (day, number, city, scheduled)
        if (not re.fullmatch(FLIGHT, number) or not city or not re.fullmatch(r"[0-9]{2}/[0-9]{2}", day) or key in seen
                or not re.fullmatch(TIME, scheduled) or (estimate and not re.fullmatch(TIME, estimate))):
            raise ValueError("Invalid or duplicate flight")
        date.fromisoformat("2000-" + "-".join(reversed(day.split("/"))))
        seen.add(key)
        results.append(dict(flight=flight, **{port.lower(): city}, date_dd_mm=day, scheduled=scheduled,
                            estimated=estimate or None, flight_status=state or None, gate=gate or None))
    if not results and clean(table) != " ".join(headers).strip():
        raise ValueError(f"Unexpected text in the empty {action} board")
    return results


def parse(page, today):
    if ("</html>" not in page or "\ufffd" in page or page.count("<table") != 2 or page.count("</table>") != 2
            or re.search(r"""rel=['"]next|pager__item|[?&]page=\d""", page, re.I)):
        raise ValueError("Changed, incomplete or paged homepage")
    empty_page.no_next_page(page)
    incoming, outgoing = re.findall(r"<table>(.*?)</table>", page, re.S)
    return {"arrivals": flights(incoming, "arrivals", today), "departures": flights(outgoing, "departures", today)}


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=["arrivals", "departures"])
    parser.add_argument("--flight", help="exact flight number, ignoring spaces and case")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    number = None
    if args.flight is not None:
        number = args.flight.replace(" ", "").upper()
        if not re.fullmatch(FLIGHT, number):
            raise Invalid("Enter a flight number such as QF1216")
    page = nzfetch.fetch_text(URL, allowed_hosts={"airport.karratha.wa.gov.au"}, timeout=14, max_bytes=600_000, same_page=True)
    now = datetime.now(ZoneInfo(ZONE))
    board = parse(page, now.date())[args.direction]
    rows = [r for r in board if not number or r["flight"].replace(" ", "") == number]
    if not board:
        empty_page.check(page)
    if board and not rows:
        raise Invalid("No matching flight on this board. Operation unknown.")
    meta = provenance(URL, OWNER, retrieved_at=now.isoformat())
    meta.update(total=len(rows), returned=len(rows), board_count=len(board), direction=args.direction,
                zone=ZONE, paging_complete=True, refresh_time=None, warning=WARNING)
    upcoming = {(now.date() + timedelta(days=d)).strftime("%d/%m") for d in (0, 1)}
    nearby = upcoming | {(now.date() + timedelta(days=d)).strftime("%d/%m") for d in (-1, 2)}
    dates = {r["date_dd_mm"] for r in board}
    if dates and (not dates & upcoming or dates - nearby):
        meta["warning"] += " Board may be old. Check the printed dates before relying on flight details."
    if not board:
        meta["warning"] += " No flights listed for this direction. Confirm flight status with the airline."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = run(argv)
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Karratha board: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australia/Perth time zone"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Karratha Airport | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['direction']} | {meta['total']} matches of {meta['board_count']} | {meta['warning']}")
        print("Flight | City | Date | Scheduled | Estimated | Status | Gate")
        for r in data["results"]:
            print(" | ".join(v or "unknown" for v in r.values()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
