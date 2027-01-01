#!/usr/bin/env python3
"""Canonical Python CLI for nz-new-mortgage-rates."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-weighted-average-interest-rates"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/b/b30/hb30.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-new-mortgage-rates"}
NOTICE = ("B30 new residential mortgage lending during the month. Simple average across banks "
          "of each bank's loan-value-weighted rate, in percent. Subject to revision.")
TERMS = {
    "B": ("A", "Floating"),
    "C": ("C6", "6 months"),
    "D": ("D1", "1 year"),
    "E": ("D18", "18 months"),
    "F": ("D2", "2 years"),
}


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
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            for cell in xml(target).findall(".//{*}sheetData/{*}row/{*}c"):
                ref = cell.attrib["r"]
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                require(ref not in data, "Duplicate cell")
                kind = cell.get("t", "n")
                if kind != "n" and name == "Data" and re.fullmatch(r"(?!A[0-9])[A-Z]+(?:[6-9]|[1-9][0-9]+)", ref):
                    # Only numeric cells are observations. Never read a Boolean or string index as a rate or balance.
                    value = ""
                elif kind == "s":
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                else:
                    require(kind == "n", "Unknown Excel value type")
                data[ref] = value
            return data
        return cells("Data"), cells("Table Description")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, month, today):
    data, info = read_book(blob)
    require(info["B1"] == PUBLISHER and info["B2"] == "New weighted average residential mortgage interest rates - hb30"
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", "Unexpected B30 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future B30 release {published}")
    preceding = published.replace(day=1) - timedelta(days=1)
    latest = preceding.replace(day=1) - timedelta(days=1)
    first = date(2021, 4, 30)
    expected = (latest.year - first.year) * 12 + latest.month - first.month + 1
    require({k for k in data if re.fullmatch("[A-Z]+5", k)} == {c + "5" for c in "ABCDEF"},
            "Changed set of terms")
    require(len([key for key in data if re.fullmatch("A[0-9]+", key) and int(key[1:]) >= 6]) == expected,
            "Incomplete month count or new release lag")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in range(expected + 5, 5, -1):
        require(excel_date(data["A" + str(i)]) == day, "Incomplete B30 month sequence")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    if not index:
        raise InputError(f"Month unavailable for B30. Range {first:%Y-%m} to {latest:%Y-%m}")
    results = []
    for col, (suffix, label) in TERMS.items():
        series = "NCFA.MAM1PR." + suffix
        require(data[col + "5"] == series and data[col + "4"] == "%" and data[col + "2"] == label,
                "B30 term, series identifier or unit changed")
        raw = data.get(col + index, "")
        value = float(raw) if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw) else 0
        rounded = round(value, 2)
        valid = rounded > 0 and value <= 100 and abs(rounded - value) < 1e-10
        results.append(dict(series=series, term=label, rate_type="floating" if col == "B" else "fixed",
                            rate_percent=rounded if valid else None))
    return published.isoformat(), latest.isoformat()[:7], selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest in selected series")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        url = WORKBOOK
        body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=500_000, headers=HEADERS,
                                             browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        if final not in (url, url + "?download=1"):
            raise ValueError("Unexpected workbook redirect")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, latest, selected, rows = parse(body, args.month, today)
        meta.update(latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=len(rows), returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        missing = [r["series"] for r in rows if r["rate_percent"] is None]
        require(len(missing) < len(rows), "No verifiable observations for selection")
        meta.update(partial=bool(missing), missing_count=len(missing), missing_series=missing)
        if missing:
            meta["notice"] += f" Partial result. Unknown observations ({len(missing)}): " + ", ".join(missing)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify B30 workbook: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, "published", meta["latest_data"], "NZ")
        print(meta["month"], meta["returned"], "terms")
        print(meta["notice"])
        for row in data["results"]:
            print(row["series"], row["term"], "unknown" if row["rate_percent"] is None else f"{row['rate_percent']:.2f}%")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
