#!/usr/bin/env python3
"""Read KiwiSaver membership snapshots by age from Inland Revenue."""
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

SOURCE_URL = "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/joining/member-demographics/number-and-age-of-kiwisaver-members"
PUBLISHER = "Inland Revenue"
LICENCE = "Adapted from Inland Revenue, Crown copyright CC BY 4.0"
BASE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/"
        "tax-statistics---current/kiwisaver-statistics/")
BOOKS = {
    "monthly": ("monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx",
                "Demographics"),
    "annual": ("annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx",
               "Demographics 7"),
}
NOTICE = ("Active or provisional KiwiSaver members by age in years. Snapshot counts include "
          "automatically enrolled members still in the provisional period. "
          "The total includes members whose age is unknown.")
BANDS = ["0 - 17", "18 - 24", "25 - 34", "35 - 44", "45 - 54", "55 - 64"]
HISTORIC = "Before 2016, members aged 65+ are included in the age bracket '55 - 64'."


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
            require(sheet.get("state", "visible") == "visible", "Hidden membership sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            table = xml(target)
            hidden = []
            for col in table.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 < low <= high, "Hidden membership labels or invalid column bounds")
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
    head = 7 if monthly else 3
    labels = BANDS + (["Age 65+", "No Information"] if monthly else ["65+", "No information"]) + ["Total"]
    title = ("Number of active/provisional KiwiSaver members, by age" if monthly else
             "Number of KiwiSaver members, by age as at 30 June")
    require(sheet["A1"] == title and sheet[f"A{head}"].lower() == "age band"
            and sheet["A18"] == "Source:", "Unexpected membership table")
    if monthly:
        notes = [sheet["A4"]] + ([sheet["A5"]] if sheet.get("A5") else [])
    else:
        require(sheet["A14"] == "Technical notes:" and sheet["A15"] == "1: " + HISTORIC,
                "Check historic age definitions")
        notes = [sheet["A15"], sheet["A16"], sheet["A20"]]
    require(all(notes) and any("provisional period" in n for n in notes), "Missing membership notes")

    columns = sorted({ref[:-len(str(head))] for ref in sheet if re.fullmatch(r"[A-Z]+" + str(head), ref)
                      and ref != f"A{head}"}, key=lambda col: (len(col), col))
    require(columns and (not monthly or len(columns) >= 13), "Incomplete membership periods")
    for ref in sheet:
        address = re.fullmatch(r"([A-Z]+)([0-9]+)", ref)
        if address and head < int(address[2]) <= head + len(labels):
            require(address[1] == "A" or address[1] in columns, "Membership column without a period")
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
            require(stamp == date(2010 + i, 6, 30), "Missing or shifted June year")
        periods[stamp.isoformat()[:7] if monthly else stamp.isoformat()] = col
        previous = stamp

    latest = max(periods)
    end = ((previous + timedelta(days=32)).replace(day=1) - timedelta(days=1)) if monthly else previous
    require(0 <= (today - end).days <= (70 if monthly else 490), f"Stale or future workbook ending {end}")
    key = selected or latest
    if key not in periods:
        raise InputError(f"Period unavailable. Range {min(periods)} to {latest}")
    selected_column = columns.index(periods[key]) + 2
    require(not any(selected_column in span for span in hidden), "Hidden membership period")
    historic = not monthly and key < "2016-06-30"
    rows, skipped = [], []
    for pos, label in enumerate(labels, head + 1):
        raw = sheet.get(f"{periods[key]}{pos}")
        if historic and label == "65+":
            require(raw is None, "Unexpected separate historic 65+ count")
            continue
        if sheet.get(f"A{pos}") != label or not re.fullmatch(r"[0-9]{1,9}", raw or ""):
            skipped.append(label)
            continue
        rows.append(dict(age_band=label, members=int(raw), is_total=label == "Total",
                         combined_with_65_plus=historic and label == "55 - 64"))
    require(rows, "No readable membership counts")
    if rows[-1]["is_total"]:
        subtotal = sum(r["members"] for r in rows[:-1])
        total = rows[-1]["members"]
        require(total > 0 and (subtotal <= total if skipped else subtotal == total),
                "Age counts disagree with published total")
    return latest, key, rows, skipped, notes


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    periods = parser.add_mutually_exclusive_group()
    periods.add_argument("--month", help="YYYY-MM, default latest month")
    periods.add_argument("--year", help="YYYY for 30 June snapshot, or latest")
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
        selected = args.month
        if args.year and args.year != "latest":
            selected = args.year + "-06-30"
        latest, key, rows, skipped, notes = parse(body, frequency, selected, datetime.now(NZ).date())
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta.update(period=key, frequency=frequency, total=len(rows) + len(skipped), returned=len(rows),
                    workbook_url=url, paging_complete=True, partial=bool(skipped), timezone="Pacific/Auckland",
                    skipped=skipped, skipped_count=len(skipped), source_notes=notes, published_at=None,
                    notice=NOTICE)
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
        for note in meta["source_notes"]:
            print(note)
        if meta["partial"]:
            print("Partial. Unknown", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            label = row["age_band"] + (" (includes 65+)" if row["combined_with_65_plus"] else "")
            print(label, "|", row["members"], "members")
        print(LICENCE, meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
