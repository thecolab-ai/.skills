#!/usr/bin/env python3
"""Read Melbourne and Geelong ship movements from Ports Victoria."""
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

OWNER = "Ports Victoria"
URL = "https://ports.vic.gov.au/marine-operations/ship-movements/"
LICENCE = "© Copyright State Government of Victoria. See https://www.vic.gov.au/copyright for exceptions."
NOTICE = ("Partial coverage. Times are Melbourne local. Ports Victoria lists Fawkner Beacon for Melbourne "
          "and Point Richards for Geelong. Do not infer berth or passenger times. Estimates can change.")
HEADINGS = ["Expected Arrivals", "Actual Arrivals", "Expected Departures", "Actual Departures"]
MOVEMENT = ["Ship Name", "Date & Time", "From", "To", "Agent"]
IN_PORT = ["Ship Name", "Berth", "Arrived", "ETD", "To", "Agent"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local(value, fmt, zone):
    dt = datetime.strptime(value, fmt).replace(tzinfo=zone)
    if dt.utcoffset() != dt.replace(fold=1).utcoffset():
        raise ValueError("Unresolved daylight saving transition in movement board")
    return dt


def cells(raw, tag):
    pattern = f"<{tag}>([^<]*)</{tag}>"
    if re.sub(pattern, "", raw).strip():
        raise ValueError("Changed or broken table cell")
    return [" ".join(html.unescape(s).split()) for s in re.findall(pattern, raw)]


def read_table(table, heading, zone, now):
    header = IN_PORT if heading == "In Port" else MOVEMENT
    parts = re.fullmatch(r'\s*<thead>\s*<tr>(.*?)</tr>\s*</thead>\s*<tbody>(.*?)</tbody>\s*', table, re.S)
    if not parts or cells(parts[1], "th") != header or re.sub(r"<tr>.*?</tr>", "", parts[2], flags=re.S).strip():
        raise ValueError("Unexpected ship table structure")
    rows = []
    for raw in re.findall(r"<tr>(.*?)</tr>", parts[2], re.S):
        values = cells(raw, "td")
        if len(values) != len(header) or not all(values[:-1]):
            raise ValueError("Incomplete movement row")
        if heading == "In Port":
            ship, berth, arrived, etd, dest, _ = values
            start = local(arrived, "%d/%m/%Y %H:%M:%S", zone)
            end = local(etd, "%d/%m/%Y %H:%M:%S", zone)
            if end < start or start > now + timedelta(minutes=5):
                raise ValueError("Inconsistent in-port times")
            rows.append(dict(ship=ship, berth=berth, arrived=start.isoformat(), etd=end.isoformat(), to=dest))
        else:
            ship, when, origin, dest, _ = values
            actual = heading.startswith("Actual")
            stamp = local(when, "%Y-%m-%d %H:%M:%S" if actual else "%b %d %Y %I:%M%p", zone)
            if actual and stamp > now + timedelta(minutes=5):
                raise ValueError("Future actual movement")
            rows.append(dict(ship=ship, time=stamp.isoformat(), origin=origin, to=dest))
    if not rows or len({tuple(row.values()) for row in rows}) != len(rows):
        raise ValueError("Empty or duplicated shipping table")
    return rows


def parse(page, heading, now):
    zone = ZoneInfo("Australia/Melbourne")
    for marker in ("Melbourne local time", "Time listed is at Fawkner Beacon", "Time listed is at Point Richards",
                   'id="inport"', "</html>"):
        if marker not in page:
            raise ValueError("Missing ship board or time information")
    body = page.split('id="myTabContent">', 1)[-1].split("</section>", 1)[0]
    headings = re.findall(r"<h3>([^<]+)</h3>", body)
    tables = re.findall(r'<table class="shipping-tables__table(?: table)?">(.*?)</table>', body, re.S)
    if (headings != HEADINGS or len(tables) != 5 or body.count("<table") != 5 or "\ufffd" in body
            or re.search(r'pagination|rel="next"|load more', body, re.I)):
        raise ValueError("Changed or partial shipping board")
    labels = re.findall(r'<p class="shipping-tables__updated">Updated ([^<]+)</p>', body)
    if len(labels) != 3 or len(set(labels)) != 1:
        raise ValueError("Missing or inconsistent update times")
    updated = local(labels[0], "%A, %B, %d, %Y, %H:%M", zone)
    if not timedelta(minutes=-5) <= now - updated <= timedelta(hours=3):
        raise ValueError("Stale or future-dated hourly board")
    return updated, read_table(tables[(headings + ["In Port"]).index(heading)], heading, zone, now)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("board", choices=("arrivals", "departures", "in-port"))
    parser.add_argument("--actual", action="store_true", help="actual instead of expected movements")
    parser.add_argument("--ship", help="part of a ship name, ignoring case")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        if args.actual and args.board == "in-port":
            raise InputError("--actual only applies to arrivals and departures")
        if args.ship is not None and not args.ship.strip():
            raise InputError("Supply a ship name")
        heading = "In Port" if args.board == "in-port" else ("Actual " if args.actual else "Expected ") + args.board.title()
        page = nzfetch.fetch_text(URL, timeout=15, max_bytes=750_000, allowed_hosts={"ports.vic.gov.au"})
        now = datetime.now(timezone.utc)
        updated, rows = parse(page, heading, now)
        results = [r for r in rows if not args.ship or args.ship.strip().casefold() in r["ship"].casefold()]
        if not results:
            raise InputError("No matching ship on this board. Movement unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.isoformat(), retrieved_at=now.isoformat())
        meta.update(board=heading, zone="Australia/Melbourne", board_rows=len(rows), total=len(results),
                    returned=len(results), paging_complete=True, partial_coverage=True, notice=NOTICE)
        return result_envelope(results, meta)
    except (ValueError, KeyError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected port data: {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Melbourne time zone data required"
        elif isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        return error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['board']} | {meta['total']} of {meta['board_rows']} rows")
        print(NOTICE)
        for row in payload["results"]:
            print(" | ".join(f"{key} {value}" for key, value in row.items()))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
