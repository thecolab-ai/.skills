#!/usr/bin/env python3
"""Read the latest quarterly camera fines workbook published by Victoria."""
import html
import unicodedata
import argparse
import calendar
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.vic.gov.au"
INDEX = "https://www.vic.gov.au/fines-location"
ZONE = "Australia/Melbourne"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MONTHS = {"1": 9, "2": 12, "3": 3, "4": 6}
SYSTEM_ONLY = {"DISTRACTED DRIVER AND SEATBELT DETECTION CAMERA SYSTEM", "MOBILE CAMERA SYSTEM"}
NOTE = ("Historical offences by offence date. Fines are nominal AUD amounts, not receipts. "
        "Counts may change. Mobile and distracted driver systems have no site breakdown here.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Listing(HTMLParser):
    def __init__(self):
        super().__init__()
        self.quarters = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attrs = dict(attrs)
        title, path = attrs.get("aria-label") or "", attrs.get("href") or ""
        if "financial year" in title.lower():
            return
        if "fines by camera and system" in title.lower() or re.search(r"/Q[1-4]_.*fines-by-camera", path, re.I):
            self.quarters.append((title, path))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def discover(page, today):
    if not re.search(r"</html>\s*$", page, re.I):
        raise ValueError("Incomplete fines listing")
    listing = Listing()
    listing.feed(page)
    listing.close()
    if len(listing.quarters) < 2:
        raise ValueError("Missing quarterly releases")
    # The publisher lists quarters newest first. Check title, filename and sequence.
    dates = []
    for title, path in listing.quarters[:2]:
        match = re.match(r"Quarter ([1-4]) ([A-Za-z]+) (?:- )?(20\d\d) - Fines by camera and system ", title, re.I)
        if not match:
            raise ValueError("Unexpected quarterly workbook title")
        quarter, month, year = match.groups()
        m = MONTHS[quarter]
        end = date(int(year), m, calendar.monthrange(int(year), m)[1])
        if not calendar.month_name[m].lower().startswith(month.lower()) or not re.fullmatch(
                rf"/sites/default/files/20\d\d-\d\d/Q{quarter}_{calendar.month_abbr[m]}(?:e|t)?_{year}"
                r"_fines-by-camera-and-system-?[.]xlsx", path, re.I):
            raise ValueError("Unexpected workbook link")
        dates.append(end)
    if not 89 <= (dates[0] - dates[1]).days <= 92 or today <= dates[0]:
        raise ValueError(f"Future or out of sequence camera quarters ending {dates[0]}")
    return dates[0], "https://" + HOST + listing.quarters[0][1]


def sheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 10_000_000:
            raise ValueError("Unexpectedly large workbook")

        def xml(path):
            data = archive.read(path)
            if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
                raise ValueError("Unexpected XML declarations")
            return ET.fromstring(data)

        if len(xml("xl/workbook.xml").findall(f"{NS}sheets/{NS}sheet")) != 1:
            raise ValueError("Expected one quarterly sheet")
        strings = ["".join(t.text or "" for t in entry.iter(NS + "t"))
                   for entry in xml("xl/sharedStrings.xml").findall(NS + "si")]
        root = xml("xl/worksheets/sheet1.xml")
    rows = {}
    for row in root.findall(f"{NS}sheetData/{NS}row"):
        n = int(row.get("r"))
        if not 1 <= n <= 5000:
            raise ValueError("Unexpected worksheet row number")
        cells = {}
        for cell in row.findall(NS + "c"):
            value = cell.findtext(NS + "v")
            if value is None and not cell.get("t") and not list(cell):
                continue
            ref = re.fullmatch("([BCD])" + str(n), cell.get("r"))
            if not ref or ref[1] in cells or not value or not re.fullmatch("[0-9]+", value):
                raise ValueError(f"Unexpected cell in row {n}")
            if cell.get("t") == "s":
                cells[ref[1]] = strings[int(value)].strip()
            elif cell.get("t") in (None, "n"):
                cells[ref[1]] = int(value)
            else:
                raise ValueError("Unexpected cell type")
        if cells:
            if n in rows or set(cells) not in ({"B"}, {"B", "C", "D"}):
                raise ValueError(f"Missing or duplicate values in row {n}")
            rows[n] = [cells[k] for k in sorted(cells)]
    return rows


def amounts(row):
    label, count, value = row
    if not label.isprintable() or not label or any(type(v) is not int or v < 0 for v in (count, value)):
        raise ValueError("Unexpected camera description, count or amount")
    return dict(infringements=count, fines_aud=value)


def reconcile(total, parts):
    for key in ("infringements", "fines_aud"):
        if not parts or total[key] != sum(part[key] for part in parts):
            raise ValueError("Workbook counts or dollar totals do not reconcile")


def parse(rows, end):
    q = next(q for q, m in MONTHS.items() if m == end.month)
    start = end.replace(month=end.month - 2, day=1)
    period = f"({start:%B} to {end:%B %Y})"
    if (rows[2] != ["Fines ($) by camera and system"] or rows[4] != [f"Q{q} {period}"]
            or rows[6] != ["Camera site", "Number of infringements", "Fines ($)"]):
        raise ValueError("Changed quarterly header or wrong dates")
    last, = [n for n, r in rows.items() if r[0].startswith("TOTAL INFRINGEMENTS ISSUED FOR ")]
    if not rows[last][0].endswith(period) or set(rows) != {2, 4, 6, last, *range(7, last - 1), *range(last + 2, last + 10)}:
        raise ValueError("Missing or unexpected quarterly rows")
    notes = []
    for n in range(last + 2, last + 10):
        note, = rows[n]
        if not note or not note.isprintable():
            raise ValueError("Invalid workbook note")
        notes.append(note)
    systems, sites = {}, []
    current = None
    for n in range(7, last - 1):
        row = rows[n]
        label = row[0]
        values = amounts(row)
        if label.isupper() and label.endswith(("CAMERA SYSTEM", "CAMERA SYSTEMS")):
            if label in systems:
                raise ValueError("Duplicate camera system")
            current = label
            systems[current] = dict(system=current, row=n, site_breakdown=current not in SYSTEM_ONLY, **values)
        elif not current or current in SYSTEM_ONLY or label.isupper():
            raise ValueError("Unrecognised system or detail")
        else:
            sites.append(dict(site=label, system=current, row=n, **values))
    if not SYSTEM_ONLY.issubset(systems) or not sites:
        raise ValueError("Incomplete coverage of systems")
    for system in systems.values():
        if system["site_breakdown"]:
            reconcile(system, [r for r in sites if r["system"] == system["system"]])
    total = amounts(rows[last])
    reconcile(total, systems.values())
    return start, total, list(systems.values()), sites, notes


def read(argv, today=None):
    meta = provenance(INDEX, "Cameras Save Lives", licence="CC BY 4.0")
    meta.update(index_url=INDEX, note=NOTE, timezone=ZONE, currency="AUD")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("command", choices=["sites", "systems"])
        parser.add_argument("search", nargs="?", type=plain)
        parser.add_argument("--limit", type=int, default=25)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.search == "" or (args.command == "sites" and not args.search):
            raise InputError("Supply a road or site description for sites, and omit blank filters")
        if not 1 <= args.limit <= 500:
            raise InputError("Use --limit 1 to 500")
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        page = nzfetch.fetch_text(INDEX, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=20, same_page=True)
        end, url = discover(page, today)
        meta.update(source_url=url, latest_data=end.isoformat(), days_since_quarter_end=(today - end).days)
        if meta["days_since_quarter_end"] > 365:
            meta["note"] += " Latest listed quarter ended over 365 days ago."
        time.sleep(2)
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=1_000_000, timeout=20, same_page=True)
        start, total, systems, sites, notes = parse(sheet(raw), end)
        key, rows = ("site", sites) if args.command == "sites" else ("system", systems)
        selected = [r for r in rows if not args.search or args.search in plain(r[key])]
        meta.update(period_start=start.isoformat(), period_end=end.isoformat(), statewide_total=total,
                    site_rows=len(sites), systems=len(systems), notes=notes, paging_complete=True,
                    matched=len(selected), returned=min(args.limit, len(selected)), partial=len(selected) > args.limit)
        if not selected:
            raise InputError("No matching published rows. Check spelling and coverage. " + meta["note"])
        return result_envelope(selected[:args.limit], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError, zlib.error, zipfile.BadZipFile,
            RuntimeError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Check quarterly camera release: {exc}", meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"Cameras Save Lives | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['period_start']} to {m['period_end']} {ZONE} | {m['days_since_quarter_end']} days since end")
        print(f"{m['returned']}/{m['matched']} matches | partial={m['partial']} | {m['note']}")
        for r in data["results"]:
            print(f"{r['system']} | {r.get('site', 'System total')} | {r['infringements']} infringements | "
                  f"AUD {r['fines_aud']:,}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
