#!/usr/bin/env python3
"""Canonical Python CLI for nz-kiwisaver-contributions."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from io import BytesIO
from decimal import Decimal
from zipfile import ZipFile, BadZipFile
import zlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/scheme-providers-payments"
PUBLISHER = "Inland Revenue"
LICENCE = "Adapted from Inland Revenue, Crown copyright CC BY 4.0"
BASE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/"
        "tax-statistics---current/kiwisaver-statistics/")
BOOKS = {
    "monthly": ("monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx",
                "Payments to Providers"),
    "annual": ("annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx",
               "Payments to providers 1"),
}
NOTICE = ("Gross payments to KiwiSaver providers through Inland Revenue in NZD millions. "
          "Excludes refunds, amounts held by IRD, direct voluntary payments and government contributions "
          "to complying funds. Subtotals overlap components. Published totals can differ due to rounding.")
PREFIX = ["Employee deductions", "Employer contributions", "Voluntary contributions", "Total member and employer"]
SUFFIX = ["Interest", "Total crown", "Total payments to providers"]


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def require(test, message):
    if not test:
        raise ValueError(message)


def read_book(blob, frequency):
    with ZipFile(BytesIO(blob)) as archive:
        def xml(path):
            entry = archive.getinfo("xl/" + path)
            require(entry.file_size <= 2_000_000, "Oversize Excel part")
            return ET.fromstring(archive.read(entry))

        book = xml("workbook.xml")
        props = book.find("{*}workbookPr")
        require(props is not None and props.get("date1904", "0") in ("0", "false"), "Changed Excel date base")
        links = {r.attrib["Id"]: r.attrib["Target"] for r in xml("_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip() for s in xml("sharedStrings.xml")]

        def cells(name):
            sheet, = [s for s in book.find("{*}sheets") if s.get("name") == name]
            require(sheet.get("state", "visible") == "visible", "Hidden payment sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            table = xml(target)
            hidden = []
            for col in table.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 < low <= high, "Hidden payment labels or invalid column bounds")
                    hidden.append(range(low, high + 1))
            rows = table.findall("{*}sheetData/{*}row")
            for cell in (c for row in rows if row.get("hidden", "0") in ("0", "false")
                         for c in row.findall("{*}c")):
                ref = cell.attrib["r"]
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                require(ref not in data, "Duplicate cell")
                if cell.get("t") == "s":
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                else:
                    if cell.get("t", "n") != "n":
                        value = ""
                data[ref] = value
            return data, hidden
        return cells(BOOKS[frequency][1])


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, frequency, selected, today):
    sheet, hidden = read_book(blob, frequency)
    monthly = frequency == "monthly"
    head = 10 if monthly else 3
    labels = PREFIX + (["Government contribution (GC)"] if monthly else
                       ["Government contribution", "Fee subsidy", "Kick-start"]) + SUFFIX
    title = ("Payments from Inland Revenue to KiwiSaver Scheme Providers" if monthly else
             "Payments to scheme providers, by category, for the year ended 30 June")
    require(sheet["A1"] == title and sheet[f"A{head}"] == "Funds to providers (gross) $m"
            and sheet[f"A{head + len(labels) + 2}"] == ("Source:" if monthly else "Technical notes:"),
            "Check table, units or total row")
    first = 4 if monthly else 16
    gc = "GC" if monthly else "government contributions"
    for i, phrase in enumerate(("Figures are gross and do not include payments refunded by providers to Inland Revenue.",
                                "Figures do not include KiwiSaver contributions held by Inland Revenue.",
                                f"Figures exclude {gc} paid to complying funds.",
                                "and exclude payments made directly to providers.")):
        require(sheet[f"A{first + i}"].endswith(phrase), "Check payment scope")

    # The monthly window rolls forward. Annual columns begin with the June 2008 year.
    columns = sorted({ref[:-len(str(head))] for ref in sheet if re.fullmatch(r"[A-Z]+" + str(head), ref)
                      and ref != f"A{head}"}, key=lambda col: (len(col), col))
    require(columns and (not monthly or len(columns) >= 13), "Incomplete payment periods")
    for ref in sheet:
        address = re.fullmatch(r"([A-Z]+)([0-9]+)", ref)
        if address and head < int(address[2]) <= head + len(labels):
            require(address[1] == "A" or address[1] in columns, "Payment column without a period")
    periods = {}
    previous = None
    for i, col in enumerate(columns, 2):
        number = 0
        for char in col:
            number = number * 26 + ord(char) - 64
        stamp = excel_date(sheet[f"{col}{head}"])
        require(number == i, "Missing date column")
        if monthly:
            require(stamp.day == 1 and (previous is None or
                    stamp == (previous + timedelta(days=32)).replace(day=1)), "Missing or shifted month")
        else:
            require(stamp == date(2006 + i, 6, 30), "Missing or shifted June year")
        periods[stamp.isoformat()[:7 if monthly else 4]] = col
        previous = stamp

    latest = max(periods)
    end = ((previous + timedelta(days=32)).replace(day=1) - timedelta(days=1)) if monthly else previous
    require(0 <= (today - end).days <= (70 if monthly else 490), f"Stale or future workbook ending {end}")
    as_at = None
    if not monthly:
        match = re.fullmatch(r"3: All figures are as at ([A-Za-z]+ [0-9]{4})\.", sheet["A27"])
        require(match, "Missing annual reference date")
        stamp = datetime.strptime(match[1], "%B %Y").date()
        require(end.replace(day=1) <= stamp <= today and stamp < end.replace(year=end.year + 1), "Check annual reference date")
        as_at = stamp.isoformat()[:7]
    key = selected or latest
    if key not in periods:
        raise InputError(f"Period unavailable. Range {min(periods)} to {latest}")
    selected_column = columns.index(periods[key]) + 2
    require(not any(selected_column in span for span in hidden), "Hidden payment period")
    rows, skipped = [], []
    for pos, label in enumerate(labels, head + 1):
        raw = sheet.get(f"{periods[key]}{pos}", "")
        if sheet.get(f"A{pos}") == label and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]+)?(?:[Ee]-[0-9]{1,3})?", raw):
            amount = Decimal(raw)
            rounded = amount.quantize(Decimal("0.00000001"))
            if abs(rounded - amount) < Decimal("0.000000001") and (rounded or not amount):
                rows.append(dict(category=label, amount=format(rounded.normalize(), "f"), unit="NZD million"))
                continue
        skipped.append(label)
    require(rows, "No readable payment amounts")
    return latest, key, rows, skipped, as_at


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    periods = parser.add_mutually_exclusive_group()
    periods.add_argument("--month", help="YYYY-MM, default latest month")
    periods.add_argument("--year", help="YYYY for year ended 30 June, or latest")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        if args.year is not None and not re.fullmatch(r"[0-9]{4}|latest", args.year):
            raise InputError("Use June year YYYY or latest")
        frequency = "annual" if args.year else "monthly"
        url = BASE + BOOKS[frequency][0]
        body, _, _ = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
        latest, key, rows, skipped, as_at = parse(body, frequency, None if args.year == "latest" else args.year or args.month,
                                  datetime.now(NZ).date())
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta.update(period=key, frequency=frequency, total=len(rows) + len(skipped), returned=len(rows),
                    workbook_url=url, paging_complete=True, partial=bool(skipped), timezone="Pacific/Auckland",
                    skipped=skipped, skipped_count=len(skipped), figures_as_at=as_at, published_at=None,
                    notice=NOTICE + (" Year ended 30 June." if args.year else ""))
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify KiwiSaver workbook: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["frequency"], meta["period"], "|", meta["returned"], "of", meta["total"], "groups")
        print(meta["notice"])
        if meta["figures_as_at"]:
            print("Figures as at", meta["figures_as_at"])
        if meta["partial"]:
            print("Partial. Unknown", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["category"], "|", row["unit"], row["amount"])
        print(LICENCE, meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
