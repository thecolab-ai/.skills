#!/usr/bin/env python3
"""Read the Port Authority of NSW cruise schedules."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Port Authority of New South Wales"
LICENCE = "Port Authority copyright. See https://www.portauthoritynsw.com.au/terms-use"
PAGE = "https://www.portauthoritynsw.com.au/cruise/sydney-harbour/sydney-harbour-cruise-schedule"
HOST = "webservices.portauthoritynsw.com.au"
EXPORT = "https://webservices.portauthoritynsw.com.au/PublicExport/PublicSiteExportTo?OutputFormat=xlsx&PortCode="
PORTS = {"sydney": "AUSYD", "eden": "AUQDN", "newcastle": "AUNTL"}
HEADER = ["Vessel", "Arrival Time", "Departure Time", "Name", "Berth Code", "Cruise Agent", "Cruise Line", "Status"]
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NOTICE = "Planned port calls only, subject to change. Export time does not establish when bookings changed."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_stamp(value, zone):
    # The workbook uses Excel 1900 dates with a minute-precision display.
    minutes = float(value) * 1440
    if not 0 < minutes < 100000000 or abs(minutes - round(minutes)) > 0.00001:
        raise ValueError("Invalid minute in port timetable")
    local = datetime(1899, 12, 30) + timedelta(minutes=round(minutes))
    stamp = local.replace(tzinfo=zone)
    if stamp.utcoffset() != stamp.replace(fold=1).utcoffset():
        raise ValueError("Unresolved daylight saving transition in schedule")
    return stamp.isoformat(timespec="minutes")


def parse(raw, now):
    zone = ZoneInfo("Australia/Sydney")
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if sum(m.file_size for m in book.infolist()) > 8_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Unexpected export archive")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        props = workbook.find(NS + "workbookPr")
        if props is None or props.get("date1904") != "0" or len(workbook.findall(".//" + NS + "sheet")) != 1:
            raise ValueError("Unexpected workbook date system or sheet count")
        created = ET.fromstring(book.read("docProps/core.xml")).findtext("{http://purl.org/dc/terms/}created", "")
        issued = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if issued.tzinfo is None or not timedelta(minutes=-5) <= now - issued <= timedelta(hours=24):
            raise ValueError("Stale or future-dated port export")
        strings = [s.findtext(NS + "t", "").strip() for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    calls = []
    for i, row in enumerate(sheet.findall(f"{NS}sheetData/{NS}row"), 1):
        if row.get("r") != str(i) or len(row) != 8:
            raise ValueError("Missing or incomplete timetable row")
        values = []
        for col, cell in zip("ABCDEFGH", row):
            if cell.get("r") != f"{col}{i}" or len(cell) != 1:
                raise ValueError("Unexpected timetable column")
            value = cell.findtext(NS + "v", "")
            if i > 1 and col in "BC" and cell.get("t", "n") == "n":
                values.append(local_stamp(value, zone))
            elif cell.get("t") == "s" and value.isdecimal() and (i == 1 or col not in "BC"):
                values.append(strings[int(value)])
            else:
                raise ValueError("Unexpected timetable cell type")
        if i == 1:
            if values != HEADER:
                raise ValueError("Timetable headings changed")
            continue
        vessel, arrival, departure, berth, code, _, line, state = values
        if not all(values) or departure < arrival:
            raise ValueError("Incomplete or reversed port call")
        calls.append(dict(vessel=vessel, arrival=arrival, departure=departure, berth=berth,
                          berth_code=code, cruise_line=line, call_status=state))
    if not calls or max(c["departure"][:10] for c in calls) < now.astimezone(zone).date().isoformat():
        raise ValueError("Empty or expired cruise schedule")
    if len({(c["vessel"], c["arrival"], c["berth_code"]) for c in calls}) != len(calls):
        raise ValueError("Duplicate schedule entry")
    return created, sorted(calls, key=lambda c: c["arrival"])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--port", choices=PORTS, required=True, type=str.lower)
    parser.add_argument("--month", metavar="YYYY-MM", help="local arrival month")
    parser.add_argument("--ship", help="exact vessel name ignoring case")
    parser.add_argument("--limit", type=int, default=10, help="first N matches in arrival order (default 10)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        if args.limit < 1:
            raise InputError("Limit must be positive")
        if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM for the arrival month")
        url = EXPORT + PORTS[args.port]
        raw, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1_000_000, allowed_hosts={HOST})
        if final != url:
            raise ValueError("Unexpected timetable redirect")
        stamp, calls = parse(raw, datetime.now(timezone.utc))
        results = [r for r in calls if (args.month is None or r["arrival"][:7] == args.month)
                   and (args.ship is None or r["vessel"].casefold() == args.ship.strip().casefold())]
        if not results:
            raise InputError("No matching call in published schedule. Coverage unknown.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(port=args.port, zone="Australia/Sydney", schedule_rows=len(calls), total=len(results),
                    returned=min(len(results), args.limit), paging_complete=True,
                    truncated=len(results) > args.limit, notice=NOTICE)
        return result_envelope(results[:args.limit], meta)
    except (ValueError, KeyError, IndexError, ET.ParseError, OSError, EOFError, OverflowError,
            zipfile.BadZipFile, zlib.error, RuntimeError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected schedule: {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Sydney time zone data required"
        elif isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {meta['source_url']} | exported {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['port'].title()} | {meta['returned']} of {meta['total']} matches | Australia/Sydney")
        print(NOTICE)
        if meta["truncated"]:
            print("Partial results. Increase --limit for more.")
        for row in payload["results"]:
            print(f"{row['arrival']} to {row['departure']} | {row['vessel']} | {row['berth']} "
                  f"({row['berth_code']}) | {row['cruise_line']} | {row['call_status']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
