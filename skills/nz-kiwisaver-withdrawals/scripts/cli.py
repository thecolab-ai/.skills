#!/usr/bin/env python3
"""Canonical Python CLI for nz-kiwisaver-withdrawals."""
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

SOURCE_URL = "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets"
PUBLISHER = "Inland Revenue"
LICENCE = "Adapted from Inland Revenue, Crown copyright CC BY 4.0"
BASE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/"
        "tax-statistics---current/kiwisaver-statistics/")
BOOKS = {
    "monthly": ("monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx",
                "Amount Withdrawn", "Number of Withdrawals"),
    "annual": ("annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx",
               "Amount withdrawn 1", "Number of withdrawals 1"),
}
NOTICE = ("Provider data can be incomplete. Distinct member counts rounded to tens. "
          "Members can appear in both groups and multiple months. Do not sum counts. "
          "Retirement and other withdrawal types excluded.")
REASONS = ["Financial hardship", "First home", "Total"]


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
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            for cell in xml(target).findall(".//{*}sheetData/{*}row/{*}c"):
                ref = cell.attrib["r"]
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                require(ref not in data, "Duplicate cell")
                if cell.get("t") == "s":
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                else:
                    require(cell.get("t", "n") == "n", "Unknown Excel value type")
                data[ref] = value
            return data
        _, amount, number = BOOKS[frequency]
        return cells(amount), cells(number)


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def monthly_cells(amounts, counts):
    ends = []
    for sheet, heading, title in ((amounts, 14, "Amount Withdrawn ($m)"), (counts, 18, "Number of Withdrawals")):
        require(sheet[f"B{heading - 1}"] == title and sheet[f"A{heading}"] == "Month"
                and [sheet[col + str(heading)].capitalize() for col in "BCD"] == REASONS,
                "Unexpected withdrawal headings")
        end = max(int(k[1:]) for k in sheet if re.fullmatch("[A-D][0-9]+", k))
        ends.append(end - heading)
    require(ends[0] == ends[1] and 0 < ends[0] < 1000, "Inconsistent monthly coverage")
    for offset in range(ends[0]):
        a, b = str(15 + offset), str(19 + offset)
        month = excel_date(amounts["A" + a])
        y, m = divmod(7 + offset, 12)
        require(month == date(2016 + y, m + 1, 1) == excel_date(counts["A" + b]),
                "Missing or misaligned withdrawal month")
        yield month, [(amounts[c + a], counts[c + b]) for c in "BCD"]


def annual_cells(amounts, counts):
    for sheet in (amounts, counts):
        require("by withdrawal reason, for the year ended 30 June" in sheet["A1"]
                and sheet["A3"] == "Withdrawal reason"
                and [sheet["A4"], sheet["A5"]] == REASONS[:2], "Changed June year headings")
    require(amounts["A6"] == "Total" and "A6" not in counts
            and "nearest $100" in amounts["A11"], "Check annual totals and rounding")
    columns = sorted(k[:-1] for k in amounts if k != "A3" and re.fullmatch("[A-Z]+3", k))
    require(columns and {k for k in counts if k != "A3" and re.fullmatch("[A-Z]+3", k)}
            == {c + "3" for c in columns}, "Inconsistent annual coverage")
    for i, col in enumerate(columns):
        day = excel_date(amounts[col + "3"])
        require(col == chr(ord("B") + i) and day == date(2012 + i, 6, 30) == excel_date(counts[col + "3"]),
                "Missing or misaligned June year")
        yield day, [(amounts[col + r], counts[col + r] if r != "6" else None) for r in "456"]


def parse(blob, frequency, selected, today):
    amounts, counts = read_book(blob, frequency)
    monthly = frequency == "monthly"
    require("distinct count of members" in counts["A5" if monthly else "A10"]
            and "nearest 10" in counts["A6" if monthly else "A12"], "Check member counts")
    periods = dict((monthly_cells if monthly else annual_cells)(amounts, counts))
    last = max(periods)
    end = ((last + timedelta(days=31)).replace(day=1) - timedelta(days=1)) if monthly else last
    require(0 <= (today - end).days <= (70 if monthly else 490), f"Stale or future workbook ending {end}")
    labels = {day.isoformat()[:7 if monthly else 4]: cells for day, cells in periods.items()}
    key = selected or max(labels)
    if key not in labels:
        raise InputError(f"Period unavailable. Range {min(labels)} to {max(labels)}")
    rows = []
    for reason, (raw, count) in zip(REASONS, labels[key], strict=True):
        if monthly:
            require(re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]+)?", raw), "Invalid monthly amount")
            value = Decimal(raw).quantize(Decimal("0.00000001"))
            require(abs(Decimal(raw) - value) < Decimal("0.000000001"), "Unexpected amount precision")
            amount = format(value, "f")
        else:
            require(raw.isdigit() and int(raw) % 100 == 0, "Invalid June year amount")
            amount = raw
        require(count is None or (count.isdigit() and int(count) % 10 == 0), "Invalid member count")
        rows.append(dict(reason=reason, amount=amount, unit="NZD million" if monthly else "NZD",
                         members=int(count) if count is not None else None, partial=count is None))
    return max(labels), key, rows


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
        latest, key, rows = parse(body, frequency, None if args.year == "latest" else args.year or args.month,
                                  datetime.now(NZ).date())
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
        note = ("June year. Amounts rounded to NZD 100. Combined member count unavailable." if args.year else
                "Monthly snapshot excludes later reversals or late approvals.")
        meta.update(period=key, frequency=frequency, total=len(rows), returned=len(rows), workbook_url=url,
                    paging_complete=True, partial=any(r["partial"] for r in rows), timezone="Pacific/Auckland",
                    notice=NOTICE + " " + note, published_at=None)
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
        for row in data["results"]:
            members = row["members"] if row["members"] is not None else "unknown"
            print(row["reason"], "|", members, "members |", row["unit"], row["amount"])
        print(LICENCE, meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
