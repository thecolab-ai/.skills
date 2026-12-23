#!/usr/bin/env python3
"""Read council resource consent statistics from the Ministry's annual NMS workbook."""
import argparse
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

PAGE = "https://environment.govt.nz/what-government-is-doing/areas-of-work/rma/national-monitoring-system/"
PUBLISHER = "Ministry for the Environment"
HOSTS = {"environment.govt.nz"}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
HEADERS = {"A": "Year", "B": "Council Type", "C": "Council", "F": "Type of resource consent",
           "H": "Type of application", "AD": "Notification decision", "AO": "Decision",
           "AX": "Processed within statutory timeframe"}
FIELDS = {"F": "consent_type", "H": "application_type", "AD": "notification",
          "AO": "decision", "AX": "within_statutory_timeframe"}
NOTICE = ("Counts are published section 1.5 records, including reviews and incomplete applications. "
          "Bundles can span rows. Each breakdown counts the same rows. Unknown means blank. "
          "Council reporting may be incomplete.")
COUNCILS = 78


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page):
    links = re.findall(r'<a href="(/assets/[^"]+\.xlsx)">([0-9]{4})/([0-9]{2}) complete dataset', page)
    if not links or "</html>" not in page.lower():
        raise ValueError("Missing complete annual workbook links")
    year = max(int(y) for _, y, _ in links)
    latest = [path for path, y, end in links if int(y) == year and int(end) == (year + 1) % 100]
    if len(latest) != 1 or not re.fullmatch(r"/assets/NMS-complete-dataset-\d{4}-\d{2}\.xlsx", latest[0]):
        raise ValueError("Unexpected latest NMS download")
    return urljoin(PAGE, latest[0]), year


def cells(row, strings):
    result = {}
    for c in row:
        col = c.get("r", "").rstrip("0123456789")
        if col not in HEADERS:
            continue
        if col in result:
            raise ValueError("Duplicate column in consent table")
        v = c.findtext(NS + "v", "")
        if v:
            if c.get("t") != "s" or not v.isdecimal():
                raise ValueError(f"Unexpected data type in {col}")
            v = strings[int(v)].strip()
        result[col] = v
    return result


def publication(book, strings, year, today):
    intro = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    text = cells(intro.find(".//" + NS + "row"), strings)["A"]
    period = f"1 July {year} to 30 June {year + 1}"
    match = re.search(r"Last updated (\d{1,2} [A-Za-z]+ \d{4})", text)
    if not match or period not in text or "National Monitoring System" not in text:
        raise ValueError("Release date or reporting period changed")
    updated = datetime.strptime(match[1], "%d %B %Y").date()
    end = date(year + 1, 6, 30)
    if not end <= updated <= today or (today - end).days > 730:
        raise ValueError("Stale or inconsistent NMS release dates")
    return period, updated.isoformat()


def parse(body, year, today):
    councils = {}
    count = last = 0
    title_seen = header_seen = False
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        for path, limit in [("xl/sharedStrings.xml", 25_000_000), ("xl/worksheets/sheet1.xml", 500_000),
                            ("xl/worksheets/sheet7.xml", 350_000_000)]:
            if book.getinfo(path).file_size > limit:
                raise ValueError("Unexpected NMS sheet size")
        strings = ["".join(e.itertext()) for e in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        period, updated = publication(book, strings, year, today)
        with book.open("xl/worksheets/sheet7.xml") as sheet:
            for _, row in ET.iterparse(sheet):
                if row.tag == NS + "dimension":
                    match = re.fullmatch(r"A1:[A-Z]+(\d+)", row.get("ref", ""))
                    if not match:
                        raise ValueError("Invalid worksheet bounds")
                    last = int(match[1])
                if row.tag != NS + "row":
                    continue
                number = int(row.get("r"))
                if number == 1:
                    title_seen = cells(row, strings)["A"] == "Section 1.5 - Resource consents"
                if not title_seen:
                    raise ValueError("Wrong NMS table")
                if number < 5:
                    continue
                data = cells(row, strings)
                row.clear()
                if number == 5:
                    if header_seen or data != HEADERS:
                        raise ValueError("Section 1.5 headings changed")
                    header_seen = True
                    continue
                if number != count + 6 or data.keys() != HEADERS.keys():
                    raise ValueError(f"Missing row or column near {number}")
                if data["A"] != f"{year}/{(year+1)%100:02d}" or not data["B"] or not data["C"]:
                    raise ValueError(f"Missing council or changed reporting year near {number}")
                if data["AX"] not in ("Yes", "No", ""):
                    raise ValueError("Statutory timeframe values changed")
                name = data["C"]
                if name not in councils:
                    councils[name] = dict(council=name, council_type=data["B"], records=0,
                                          **{key: Counter() for key in FIELDS.values()})
                summary = councils[name]
                if summary["council_type"] != data["B"]:
                    raise ValueError("Inconsistent council type")
                summary["records"] += 1
                for col, key in FIELDS.items():
                    summary[key][data[col] or "Unknown"] += 1
                count += 1
    if not header_seen or not count or count + 5 != last or len(councils) != COUNCILS:
        raise ValueError("Incomplete consent table or council coverage changed")
    return councils, count, period, updated


def normal(label):
    return "".join(c for c in unicodedata.normalize("NFD", label.casefold()) if c.isalnum())


def select(councils, names):
    if not names:
        return list(councils.values())
    result = []
    for name in names:
        key = normal(name)
        matches = [c for c in councils if normal(c) == key]
        if not matches:
            matches = [c for c in councils if key and key in normal(c)]
        if len(matches) != 1:
            raise InputError(f"Unknown or ambiguous council. Choose from {sorted(matches or councils)}")
        record = councils[matches[0]]
        if record not in result:
            result.append(record)
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    parser.add_argument("--council", action="append", help="unique name fragment, repeatable. Default all")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(PAGE, timeout=15, allowed_hosts=HOSTS, max_bytes=3_000_000)
        url, year = release(page)
        body, _, url = nzfetch.fetch_bytes(url, timeout=40, allowed_hosts=HOSTS, max_bytes=45_000_000)
        councils, count, period, updated = parse(body, year, datetime.now(NZ).date())
        rows = select(councils, args.council)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, OSError, EOFError,
            zipfile.BadZipFile, zlib.error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        message = str(exc)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        elif code == 6:
            message = f"Cannot verify NMS workbook: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(url, PUBLISHER, licence="CC BY 4.0", latest_data=updated)
    meta.update(period_nz=period, council_count=len(councils), returned=len(rows), source_records=count,
                paging_complete=True, note=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{period} NZ | updated {updated} | {len(rows)} of {len(councils)} councils | {count} source records")
        print(NOTICE)
        for row in rows:
            print(f"\n{row['council']} ({row['council_type']}) | {row['records']} records")
            for key in FIELDS.values():
                print(key.replace("_", " "), " | ".join(f"{k}={v}" for k, v in row[key].items()))
        print(PUBLISHER, "CC BY 4.0", url, meta["retrieved_at"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
