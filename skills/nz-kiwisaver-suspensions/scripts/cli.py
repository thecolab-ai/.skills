#!/usr/bin/env python3
"""Read KiwiSaver savings suspensions by type and duration from Inland Revenue."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from io import BytesIO
from zipfile import ZipFile, BadZipFile
import zlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/savings-suspensions"
PUBLISHER = "Inland Revenue"
LICENCE = "Adapted from Inland Revenue, Crown copyright CC BY 4.0"
BASE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/"
        "tax-statistics---current/kiwisaver-statistics/")
URL = BASE + "monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx"
TABLES = {
    "type": ("Suspensions1", 9, "Suspension Type", ["Financial Hardship", "Ordinary", "Total"]),
    "duration": ("Suspensions2", 12, "Duration (Months)", [str(i) for i in range(3, 13)] + ["Total"]),
}
NOTICE = ("Members on a KiwiSaver savings suspension in this month. Type and duration in months "
          "describe the same members. Do not add across breakdowns or months.")


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def require(test, message):
    if not test:
        raise ValueError(message)


def read_book(blob):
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
            require(sheet.get("state", "visible") == "visible", "Hidden suspension sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            table = xml(target)
            hidden = []
            for col in table.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 < low <= high, "Hidden suspension labels or invalid column bounds")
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
        return {key: cells(spec[0]) for key, spec in TABLES.items()}


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def periods(sheet, group):
    _, head, heading, labels = TABLES[group]
    require(sheet["A1"] == "Number of savings suspensions, by " + group
            and sheet[f"A{head}"] == heading and sheet[f"A{head + len(labels) + 2}"] == "Source:",
            f"Unexpected {group} table")
    columns = set()
    for ref in sheet:
        address = re.fullmatch(r"([A-Z]+)([0-9]+)", ref)
        if address and address[1] != "A" and head <= int(address[2]) <= head + len(labels):
            columns.add(address[1])
    require(len(columns) >= 13, "Incomplete monthly series")
    months = {}
    previous = None
    for i, col in enumerate(sorted(columns, key=lambda x: (len(x), x)), 2):
        number = 0
        for char in col:
            number = number * 26 + ord(char) - 64
        stamp = excel_date(sheet[f"{col}{head}"])
        require(number == i and stamp.day == 1 and (previous is None or
                stamp == (previous + timedelta(days=32)).replace(day=1)), "Missing or shifted month")
        months[stamp.isoformat()[:7]] = (col, number)
        previous = stamp
    return months


def parse(blob, selected, today):
    tables = read_book(blob)
    months = periods(tables["type"][0], "type")
    require(months == periods(tables["duration"][0], "duration"), "Different reporting months")
    latest = max(months)
    end = (date.fromisoformat(latest + "-01") + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    require(0 <= (today - end).days <= 70, f"Stale or future workbook ending {end}")
    key = selected or latest
    if key not in months:
        raise InputError(f"Month unavailable. Range {min(months)} to {latest}")
    col, number = months[key]
    rows, skipped, totals = [], [], set()
    for group, (sheet, hidden) in tables.items():
        require(not any(number in span for span in hidden), f"Hidden {group} period")
        _, head, _, labels = TABLES[group]
        for pos, label in enumerate(labels, head + 1):
            raw = sheet.get(f"{col}{pos}")
            if sheet.get(f"A{pos}") != label or not re.fullmatch(r"[0-9]{1,9}", raw or ""):
                skipped.append(f"{group} {label}")
                continue
            if label == "Total":
                totals.add(int(raw))
            rows.append(dict(breakdown=group, label=label, members=int(raw), is_total=label == "Total"))
    require(rows and len(totals) <= 1, "No readable counts or conflicting published totals")
    if totals:
        total = totals.pop()
        for group, (_, _, _, labels) in TABLES.items():
            counts = [r["members"] for r in rows if r["breakdown"] == group and not r["is_total"]]
            require(sum(counts) == total if len(counts) == len(labels)-1 else sum(counts) <= total,
                    f"{group} counts disagree with total")
    return latest, key, rows, skipped


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest month")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        body, _, _ = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
        latest, key, rows, skipped = parse(body, args.month, datetime.now(NZ).date())
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta.update(period=key, total=len(rows) + len(skipped), returned=len(rows), duration_unit="months",
                    workbook_url=URL, paging_complete=True, partial=bool(skipped), timezone="Pacific/Auckland",
                    skipped=skipped, skipped_count=len(skipped), published_at=None, notice=NOTICE)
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
        print(meta["period"], "|", meta["returned"], "of", meta["total"], "rows")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial. Unknown", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            label = row["breakdown"] + " " + row["label"]
            print(label, "|", row["members"], "members")
        print(LICENCE, meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
