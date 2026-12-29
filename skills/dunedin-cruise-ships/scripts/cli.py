#!/usr/bin/env python3
"""Read Port Otago cruise ship arrivals, berth shifts and departures."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.portotago.co.nz"
URL = "https://www.portotago.co.nz/marine-and-shipping/shipping-schedule/cruise-ships"
PREFIX = "https://www.portotago.co.nz/assets/Schedule/Cruise-Ships/CSV/WebsiteShipping-CruiseShipSchedule-"
COLUMNS = ["Date", "Vessel", "IMO_No", "Agent1", "Move", "Berth", "Time", "FromPort", "ToPort", "Trade"]
MOVES = ("arrival", "shift", "departure")
NOTICE = ("Scheduled movements only. Times assumed local to Port Otago. Changes may lag. "
          "No confirmed update time, actual movements or passenger times.")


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


class Schedule(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            if self.row is not None:
                raise ValueError("Nested schedule row")
            self.row = []
        elif tag in ("td", "th"):
            if self.row is None or self.cell is not None:
                raise ValueError("Unexpected schedule cell")
            self.cell = tag
            self.parts = []

    def handle_data(self, text):
        if self.cell:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if self.cell != tag:
                raise ValueError("Broken schedule cell")
            self.row.append("".join(self.parts).strip().lstrip("\ufeff"))
            self.cell = None
        elif tag == "tr":
            if self.cell or self.row is None:
                raise ValueError("Broken schedule row")
            self.rows.append(self.row)
            self.row = None


def source(page, now):
    if (page.count("</html>") != 1 or page.count('id="schedule-table"') != 1
            or "\ufffd" in page or re.search(
                r"""\brel\s*=\s*['"]?next\b|<a\b[^>]*\bhref\s*=\s*["'][^"']*[?&](?:amp;)?page=\d+""", page, re.I)):
        raise ValueError("Incomplete or paged cruise schedule")
    stamp, = re.findall(r'href="' + re.escape(PREFIX) + r'(\d{10})\.csv"', page)
    # The filename rotates with the export. Use its apparent Unix time only as a guard.
    age = now - datetime.fromtimestamp(int(stamp), timezone.utc)
    if age < -timedelta(minutes=5):
        raise ValueError("CSV filename suggests a future export")
    table, = re.findall(r'<table [^>]*id="schedule-table"[^>]*>(.*?)</table>', page, re.S)
    parser = Schedule()
    parser.feed(table)
    parser.close()
    if len(parser.rows) < 2 or parser.row is not None:
        raise ValueError("Missing or broken schedule rows")
    return PREFIX + stamp + ".csv", parser.rows, age


def movements(payload, visible):
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig")), strict=True)
    data = [[v.strip() for v in row] for row in reader if row]
    if len(data) < 2 or data[0] != COLUMNS or data != visible:
        raise ValueError("Changed or conflicting CSV and web schedule")
    seen = {}
    conflicts = set()
    skipped = []
    for number, values in enumerate(data[1:], 2):
        label = f"row {number} ({values[1] if len(values) > 1 and values[1] else 'unknown vessel'})"
        if len(values) != len(COLUMNS):
            skipped.append(label + " unexpected columns")
            continue
        day, vessel, imo, agent, move, berth, time, origin, destination, trade = values
        imo = imo if re.fullmatch(r"[0-9]{7}", imo) else None
        try:
            stamp = datetime.strptime(day + " " + time, "%d %b %y %H:%M")
        except ValueError:
            skipped.append(label + " invalid date or time")
            continue
        key = (stamp, imo or vessel.casefold(), move.lower())
        if (not vessel or not re.fullmatch(r"\d{1,2}:\d{2}", time)
                or move.lower() not in MOVES or trade != "CRUISE"):
            skipped.append(label + " invalid movement")
            continue
        row = dict(date=stamp.date().isoformat(), time=stamp.strftime("%H:%M"), vessel=vessel, imo=imo,
                   move=move, berth=berth or None, from_port=origin or None, to_port=destination or None,
                   agent=agent or None)
        if key in seen:
            first, previous = seen[key]
            if previous != row and key not in conflicts:
                conflicts.add(key)
                skipped.append(first + " conflicting duplicate")
            skipped.append(label + (" conflicting duplicate" if key in conflicts else " duplicate"))
        else:
            seen[key] = (label, row)
    rows = [row for key, (_, row) in seen.items() if key not in conflicts]
    rows.sort(key=lambda r: (r["date"], r["time"]))
    if skipped and not rows:
        raise ValueError("No readable schedule dates")
    return rows, skipped


def fetch_schedule():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != URL:
        raise ValueError("Unexpected source redirect")
    return raw.decode("utf-8")


def lookup(args):
    vessel = plain(args.vessel) if args.vessel is not None else ""
    if args.vessel is not None and not vessel:
        raise InputError("Supply part of a vessel name")
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("Use a valid local date YYYY-MM-DD") from None
    page = fetch_schedule()
    url, visible, age = source(page, datetime.now(timezone.utc))
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
    if final.partition("#")[0] != url:
        raise ValueError("Unexpected export redirect")
    rows, skipped = movements(body, visible)
    matches = [r for r in rows if (not args.date or r["date"] == args.date)
               and (not args.move or r["move"].lower() == args.move) and vessel in plain(r["vessel"])]
    warning = ""
    if skipped:
        warning = f"Skipped {len(skipped)} CSV rows: {', '.join(skipped)}. Coverage partial. "
    if age > timedelta(hours=3) or (rows and rows[-1]["date"] < datetime.now(NZ).date().isoformat()):
        warning += "Stale export or schedule. Current movements unknown. "
    if not matches and skipped:
        raise ValueError(warning + "Cannot rule out matches.")
    elif not matches:
        raise InputError(warning + f"No matching movement in the published schedule "
                         f"({rows[0]['date']} to {rows[-1]['date']}). Other movements unknown.")
    meta = provenance(URL, "Port Otago Limited", licence="All rights reserved", latest_data=rows[-1]["date"])
    meta.update(csv_url=url, timezone="Pacific/Auckland", total=len(visible) - 1, partial=bool(skipped), returned=len(matches),
                skipped=skipped, skipped_count=len(skipped), first_date=rows[0]["date"],
                paging_complete=True, note=warning + NOTICE)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Port date YYYY-MM-DD")
    parser.add_argument("--vessel", help="part of a ship name")
    parser.add_argument("--move", choices=MOVES, type=plain)
    parser.add_argument("--json", action="store_true")
    try:
        result = lookup(parser.parse_args(argv))
    except (ValueError, csv.Error, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Cruise schedule unknown: {exc}", provenance(URL, "Port Otago Limited"),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(URL, result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"Port Otago | {m['returned']} of {m['total']} movements | Pacific/Auckland")
        if m["total"]:
            print(f"Schedule {m['first_date']} to {m['latest_data']} | {m['note']}")
        else:
            print(m["note"])
        for r in result["results"]:
            print(f"{r['date']} {r['time']} | {r['vessel']} IMO {r['imo'] or 'unknown'} | {r['move']} | {r['berth'] or 'unknown'} | "
                  f"From {r['from_port'] or 'unknown'} | To {r['to_port'] or 'unknown'} | Agent {r['agent'] or 'unknown'}")
        print(f"{URL} | Retrieved {m['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
