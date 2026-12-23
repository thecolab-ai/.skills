#!/usr/bin/env python3
"""Read NSW Fair Trading monthly rental bond lodgements."""
import argparse
import calendar
import io
import json
import re
import sys
import zipfile
import zlib
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nsw.gov.au"
SOURCE_URL = ROOT + "/housing-and-construction/rental-forms-surveys-and-data/rental-bond-data"
PUBLISHER = "NSW Fair Trading"
LICENCE = "CC BY 4.0. © State of New South Wales. For current information go to www.nsw.gov.au."
TYPES = {"F": "Flat/unit", "H": "House", "T": "Terrace/townhouse/semi-detached",
         "O": "Other", "U": "Unknown"}
HEADER = ["Lodgement Date", "Postcode", "Dwelling Type", "Bedrooms", "Weekly Rent"]
OPTIONS = dict(timeout=10, allowed_hosts={"www.nsw.gov.au"}, max_bytes=3_000_000)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(html, month, today):
    section = html.partition("Lodgements - monthly data")[2]
    section, end, _ = section.partition("Lodgements - annual data")
    if not end:
        raise ValueError("Missing monthly lodgements section")
    files = {}
    links = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', section, re.S)
    if not links or len(links) != len(re.findall(r"<li\b", section)):
        raise ValueError("Incomplete monthly download list")
    for path, label in links:
        match = re.fullmatch(r"Rental bond lodgement data - (\w+ \d{4}) \(XLSX [^)]+\)", label)
        if not match or not re.fullmatch(r"/sites/default/files/noindex/[\d-]+/[\w-]+\.xlsx", path):
            raise ValueError("Monthly workbook link changed")
        period = datetime.strptime(match[1], "%B %Y").strftime("%Y-%m")
        if period in files:
            raise ValueError("Duplicate monthly workbook")
        files[period] = ROOT + path
    if not month:
        month = max(files)
        year, number = map(int, month.split("-"))
        lag = (today.year - year) * 12 + today.month - number
        if not 1 <= lag <= 2:
            raise ValueError(f"Latest workbook {month} is stale or unexpected")
    if month not in files:
        raise InputError(f"Month unavailable. Monthly links span {min(files)} to {max(files)}")
    if month >= today.strftime("%Y-%m"):
        raise ValueError("Expected a completed lodgement month")
    return month, files[month]


def cells(row, strings):
    values = {}
    for cell in row.findall("{*}c"):
        value = cell.findtext("{*}v")
        if value is None and not len(cell):
            continue  # formatting only
        ref = cell.get("r", "")
        if (not value or cell.find("{*}f") is not None or not re.fullmatch("[A-E][0-9]+", ref)
                or ref[1:] != row.get("r") or ref[0] in values):
            raise ValueError("Unexpected worksheet cell")
        if cell.get("t") == "s":
            if not value.isdecimal() or int(value) >= len(strings):
                raise ValueError("Bad shared string reference")
            value = strings[int(value)]
        elif cell.get("t", "n") != "n":
            raise ValueError("Unexpected worksheet cell type")
        values[ref[0]] = value.strip()
    return [values[key] for key in sorted(values)]


def read_month(body, month):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        def xml(path):
            if archive.getinfo(path).file_size > 16_000_000:
                raise ValueError("Oversized workbook member")
            return ET.fromstring(archive.read(path))

        strings = ["".join(t.text or "" for t in si.findall(".//{*}t")) for si in xml("xl/sharedStrings.xml")]
        sheet = xml("xl/worksheets/sheet1.xml")
    rows = sheet.findall("{*}sheetData/{*}row")
    dimension = sheet.find("{*}dimension")
    if (len(rows) < 4 or dimension is None or dimension.get("ref") != f"A1:E{len(rows)}"
            or any(row.get("r") != str(i) for i, row in enumerate(rows, 1))):
        raise ValueError("Incomplete workbook rows")
    first = date.fromisoformat(month + "-01")
    title = first.strftime("NSW Fair Trading Residential Rental Bond Lodgements %B %Y")
    if ([" ".join(v.split()) for v in cells(rows[0], strings)] != [title]
            or cells(rows[1], strings) or cells(rows[2], strings) != HEADER):
        raise ValueError("Lodgement title, month or column headings changed")
    lower = (first - date(1899, 12, 30)).days
    upper = lower + calendar.monthrange(first.year, first.month)[1]
    # Formatting can extend the sheet beyond its last lodgement, hidden or visible.
    while len(rows) > 3 and not cells(rows[-1], strings):
        rows.pop()
    records = []
    for row in rows[3:]:
        data = cells(row, strings)
        if len(data) != 5:
            raise ValueError(f"Incomplete lodgement row {row.get('r')}")
        day, postcode, kind, beds, rent = data
        if (not day.isdecimal() or not lower <= int(day) < upper
                or not re.fullmatch("[0-9]{4}", postcode)
                or not re.fullmatch("[A-Z0-9]+", kind)
                or not re.fullmatch(r"U|[0-9]+", beds)
                or not re.fullmatch(r"U|[0-9]+(?:\.[0-9]+)?", rent)):
            raise ValueError(f"Unexpected date or value at row {row.get('r')}")
        records.append((postcode, kind, beds, rent))
    if not records:
        raise ValueError("No lodgement records")
    return records


def lookup(args, records):
    counts = Counter((kind, beds, rent) for postcode, kind, beds, rent in records
                     if postcode == args.postcode and args.dwelling in (None, kind)
                     and args.bedrooms in (None, beds))
    if not counts:
        raise InputError("No published rows for that postcode and filters in this month")
    return [dict(postcode=args.postcode, dwelling_code=kind,
                 dwelling=TYPES.get(kind, "Unlisted code"), bedrooms=beds,
                 weekly_rent_aud=None if rent == "U" else rent, lodgements=count)
            for (kind, beds, rent), count in sorted(counts.items())]


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    rents = parser.add_subparsers(required=True).add_parser("rents", allow_abbrev=False,
                                                            help="weekly rent counts by postcode")
    rents.add_argument("postcode")
    rents.add_argument("--month", help="YYYY-MM, defaults to latest release")
    rents.add_argument("--dwelling", type=str.upper, help="published code, e.g. F, H, T, O or U")
    rents.add_argument("--bedrooms", type=str.upper, help="number or U for unknown")
    rents.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Supply a four-digit postcode")
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM")
        if args.bedrooms is not None and not re.fullmatch(r"U|[0-9]+", args.bedrooms):
            raise InputError("Use a bedroom count or U")
        html = nzfetch.fetch_text(url, **OPTIONS)
        month, url = release(html, args.month, datetime.now(ZoneInfo("Australia/Sydney")).date())
        body = nzfetch.fetch_bytes(url, **OPTIONS)[0]
        records = read_month(body, month)
        results = lookup(args, records)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=month)
        meta.update(workbook_rows=len(records), lodgements=sum(r["lodgements"] for r in results),
                    groups=len(results), complete=True)
        return result_envelope(results, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError,
            OSError, EOFError, zlib.error, LookupError) as exc:
        code, message = 6, f"Cannot verify monthly data: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER))


def main(argv):
    payload = query(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{PUBLISHER} | {meta['latest_data']} | lodgements: {meta['lodgements']} "
              f"from {meta['workbook_rows']} rows | groups returned: {meta['groups']}")
        for r in payload["results"]:
            print(r["postcode"], r["dwelling_code"], r["dwelling"], "| bedrooms:", r["bedrooms"],
                  "| AUD/week:", r["weekly_rent_aud"] or "unknown", "| lodgements:", r["lodgements"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
