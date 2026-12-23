#!/usr/bin/env python3
"""Read one historical month from BITRE's top 20 airport workbook."""
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.bitre.gov.au/resource/aviation/airport-traffic-data"
OWNER = "Bureau of Infrastructure and Transport Research Economics"
TERMS = "https://www.infrastructure.gov.au/utilities/copyright.aspx"
NATIONAL = "All Australian Airports"
NOTICE = ("Scheduled RPT movements only. Domestic passengers count at both airports. "
          "National row covers all airports. BITRE warns figures may be missing, partial or estimated. "
          "Historical release, newer revisions unknown.")
SECTORS = ("domestic_including_regional", "international", "total")
DIRECTIONS = ("inbound", "outbound", "total")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def release(page, today):
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete publication page")
    stamp, = re.findall(r"<span>Release date</span>\s*<strong>([^<]+)</strong>", page)
    released = datetime.strptime(stamp, "%d %B %Y").date()
    link, = re.findall(r'href="(https://www\.bitre\.gov\.au/sites/default/files/documents/'
                       r'Monthly%20airport%20traffic%20[^"/?]+\.xlsx)"', page, re.I)
    period, = re.findall(r">Monthly airport traffic data for top 20 airports - January 2009 "
                         r"to current - ([A-Za-z]+ [0-9]{4})<", page)
    end = datetime.strptime(period, "%B %Y").date()
    if released > today or end > released or end.year < 2009:
        raise ValueError("Inconsistent report dates")
    return link, released.isoformat(), period, end.isoformat()[:7]


def part(archive, name):
    info = archive.getinfo("xl/" + name + ".xml")
    if info.file_size > 6_000_000:
        raise ValueError("Oversized workbook part")
    xml = archive.read(info)
    if b"<!DOCTYPE" in xml:
        raise ValueError("Unexpected XML declaration")
    return ET.fromstring(xml)


def counts(values):
    if len(values) != 9 or not all(v.isascii() and v.isdigit() for v in values):
        raise ValueError("Missing or invalid movement count")
    matrix = [list(map(int, values[i:i+3])) for i in (0, 3, 6)]
    for a, b, total in [*matrix, *zip(*matrix)]:
        if a + b != total:
            raise ValueError("BITRE movement totals differ")
    return {k: dict(zip(DIRECTIONS, row)) for k, row in zip(SECTORS, matrix)}


def table(archive, strings, number, period, month, end):
    rows = part(archive, f"worksheets/sheet{number}").find("{*}sheetData")
    if rows is None:
        raise ValueError("Missing traffic table")
    passengers = number == 1
    line = 7 if passengers else 6
    label = "Revenue Passengers" if passengers else "Aircraft Movements"
    headers = {
        1: {"A": "REPORT PERIOD: January 2009 to " + period},
        2: {"A": "Regular Public Transport (RPT) operations only"},
        line-2: {"D": "DOMESTIC and REGIONAL AIRLINES", "G": "INTERNATIONAL AIRLINES",
                 "J": "TOTAL PASSENGERS" if passengers else "TOTAL MOVEMENTS"},
        line-1: dict.fromkeys("DGJ", label),
        line: dict(zip("ABCDEFGHIJKL", ["AIRPORT", "Year", "Month"] + ["INBOUND", "OUTBOUND", "TOTAL"]*3))
    }
    selected = {}
    seen = set()
    for row in rows:
        index = int(row.attrib["r"])
        cells = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            ref = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not ref or ref[1] in cells or cell.get("t", "n") not in {"s", "n", "str"}:
                raise ValueError("Invalid cell")
            cells[ref[1]] = strings[int(raw)] if cell.get("t") == "s" and raw.isdigit() else raw
        if index <= line:
            if index in headers and cells != headers.pop(index):
                raise ValueError("Report date, layout or units changed")
            continue
        if not cells:
            continue
        if set(cells) != set("ABCDEFGHIJKL"):
            raise ValueError("Incomplete traffic row")
        name = cells["A"].strip()
        date = datetime(int(cells["B"]), int(cells["C"]), 1).isoformat()[:7]
        key = (name.casefold(), date)
        if not name or not "2009-01" <= date <= end or key in seen:
            raise ValueError("Unknown or duplicate airport month")
        seen.add(key)
        if date == month:
            selected[name] = counts([cells[k] for k in "DEFGHIJKL"])
    months = (int(end[:4])-2009)*12 + int(end[-2:])
    if headers or len(selected) != 21 or NATIONAL not in selected or len(seen) != months*21:
        raise ValueError("Incomplete top 20 or national series")
    return selected, seen


def parse(blob, period, month, end):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        strings = ["".join(t.text or "" for t in s.findall("./{*}t"))
                   for s in part(archive, "sharedStrings")]
        passengers, keys = table(archive, strings, 1, period, month, end)
        aircraft, other = table(archive, strings, 4, period, month, end)
    if keys != other or passengers.keys() != aircraft.keys():
        raise ValueError("Airport series differ between worksheets")
    return [dict(airport=name, month=month, revenue_passenger_movements=values,
                 aircraft_movements=aircraft[name]) for name, values in passengers.items()]


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", required=True, help="YYYY-MM")
    parser.add_argument("--airport", type=str.strip, help="exact BITRE name")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[012])", args.month) or args.airport == "":
        raise Invalid("Use YYYY-MM and a nonblank airport name")
    opts = dict(allowed_hosts={"www.bitre.gov.au"}, timeout=18)
    page = nzfetch.fetch_text(URL, max_bytes=500_000, **opts)
    link, released, period, end = release(page, datetime.now(timezone.utc).date())
    if not "2009-01" <= args.month <= end:
        raise Invalid(f"Available months: 2009-01 to {end}")
    blob, _, final = nzfetch.fetch_bytes(link, max_bytes=2_000_000, **opts)
    rows = parse(blob, period, args.month, end)
    if args.airport:
        rows = [r for r in rows if args.airport.casefold() == r["airport"].casefold()]
        if not rows:
            raise Invalid("Unknown airport. Omit --airport to see all published names.")
    meta = provenance(URL, OWNER, latest_data=end)
    meta.update(release_date=released, workbook=final, total=len(rows), returned=len(rows),
                paging_complete=True, attribution="© Commonwealth of Australia", terms=TERMS,
                warning=NOTICE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = run(argv)
    except (ValueError, KeyError, IndexError, OverflowError, ET.ParseError, OSError, RuntimeError,
            zipfile.BadZipFile, zlib.error, EOFError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify BITRE workbook: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, (nzfetch.FetchError, TimeoutError)):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"BITRE | {URL} | {meta['attribution']} | {TERMS}")
        print(f"Released {meta['release_date']} through {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"All {meta['total']} matches. {NOTICE}")
        for r in data["results"]:
            print(r["airport"], r["month"], "| inbound / outbound / total")
            for key in ("revenue_passenger_movements", "aircraft_movements"):
                print(key.replace("_", " "), " | ".join(
                    s.replace("_", " ") + " " + "/".join(str(v) for v in counts.values())
                    for s, counts in r[key].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
