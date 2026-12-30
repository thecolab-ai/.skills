#!/usr/bin/env python3
"""Canonical Python CLI for nz-mortgage-borrowers."""
from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from io import BytesIO
from zipfile import ZipFile, BadZipFile
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-borrower-type"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c31/hc31.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-mortgage-borrowers"}
NOTICE = ("C31 registered bank commitments, including loan increases. Counts are loans, not people. "
          "NZD millions rounded independently. LVR breakdowns overlap. Subject to revision.")
BORROWERS = {
    "total": ("All borrower types", "A"),
    "first-home": ("First home buyers", "C1"),
    "other-owners": ("Other owner-occupiers", "C2"),
    "investors": ("Investors", "N"),
    "business": ("Business purposes", "P"),
}
# The two blocks of 20 columns pair values with loan counts. The last five
# columns of each block repeat the investor total and split it at 70% and 60%.
BANDS = [
    ("Total", "A"), ("Higher than 80% LVR", "B"), ("Less than or equal to 80% LVR", "C"),
]
INVESTOR_BANDS = [
    ("Higher than 70% LVR", "D"), ("Less than or equal to 70% LVR", "E"),
    ("Higher than 60% LVR", "F"), ("Less than or equal to 60% LVR", "T"),
]
VALUE_COLS = "BCDEFGHIJKLMNOPQRSTU"
COUNT_COLS = "V W X Y Z AA AB AC AD AE AF AG AH AI AJ AK AL AM AN AO".split()


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def borrower_key(query):
    term = plain(query)
    if term == "fhb":
        return "first-home"
    for key, (label, _) in BORROWERS.items():
        if term in (plain(key), plain(label), plain(label.removesuffix("s"))):
            return key
    return query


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
                observation = name == "Data" and re.fullmatch(r"[A-Z]{1,2}(?:[6-9]|[1-9]\d+)", ref)
                if cell.get("t") == "e" or (observation and cell.get("t", "n") not in ("n", "s")):
                    # Preserve Excel errors as blanks. Required headers and dates are checked below.
                    value = ""
                elif cell.get("t") == "s":
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                else:
                    require(cell.get("t", "n") == "n", "Unknown Excel value type")
                data[ref] = value
            return data
        return cells("Data"), cells("Table Description")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, month, today):
    data, info = read_book(blob)
    require(info["B2"] == "New Residential Mortgage Lending by Borrower type - C31"
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", "Unexpected C31 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C31 release {published}")
    first = date(2014, 8, 31)
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C31 month sequence")
    latest = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - latest).days <= 40, "Unexpected lag or missing latest C31 month")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C31 month end")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(excel_date(data["A6"]) == first, "Changed C31 start month")
    if not index:
        raise InputError(f"Month unavailable for C31. Range {first:%Y-%m} to {latest:%Y-%m}")
    columns = {"A", *VALUE_COLS, *COUNT_COLS}
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == columns, "Changed C31 series")
    results, missing = [], []
    for pos, (value_col, count_col) in enumerate(zip(VALUE_COLS, COUNT_COLS)):
        memo = pos >= 15
        borrower = "investors" if memo else list(BORROWERS)[pos % 5]
        label, suffix = BORROWERS[borrower]
        band, prefix = ([BANDS[0], *INVESTOR_BANDS][pos - 15] if memo else BANDS[pos // 5])
        numbers, series_ids = [], []
        for n, col, kind, unit in [(1, value_col, "lending", "NZDm"), (2, count_col, "borrowers", "no")]:
            group = "MEMO ITEM: Lending to investors" if memo else f"{band} {kind}"
            heading = f"{band} {kind}" if memo else label
            title = data[col + "2"].split(". ", 1)[-1].split(" (")[0]
            series = f"LVRN.MMB{n}.{prefix}{suffix}"
            require(data[col + "1"] == group and title == heading and data[col + "5"] == series
                    and data[col + "4"] == unit, f"Changed C31 column {col}")
            series_ids.append(series)
            raw = data.get(col + index, "")
            if re.fullmatch("[0-9]{1,18}", raw):
                numbers.append(int(raw))
            else:
                missing.append(col + index)
                numbers.append(None)
        if pos == 15:
            for key, value in zip(("nzd_million", "committed_loans"), numbers):
                if results[3][key] is None:
                    results[3][key] = value
                elif value is not None:
                    require(results[3][key] == value, "Inconsistent investor total")
            continue
        results.append(dict(borrower=borrower, borrower_type=label, lvr=band,
                            amount_series=series_ids[0], count_series=series_ids[1],
                            nzd_million=numbers[0], committed_loans=numbers[1]))
    return published.isoformat(), latest.isoformat()[:7], selected, results, missing


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest in selected series")
    parser.add_argument("--borrower", type=borrower_key, choices=BORROWERS,
                        help="Also accepts C31 borrower labels or FHB. Omit to include all groups")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        url = WORKBOOK
        body, _, final_url = nzfetch.fetch_bytes(
            url, timeout=15, max_bytes=500_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(url).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz"
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ workbook")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, latest, selected, rows, missing = parse(body, args.month, today)
        total = len(rows)
        if args.borrower:
            rows = [r for r in rows if r["borrower"] == args.borrower]
        require(any(r["nzd_million"] is not None or r["committed_loans"] is not None for r in rows),
                "No usable observations for this selection")
        notice = NOTICE
        if missing:
            notice += f" Partial month. Missing or invalid cells ({len(missing)}): {', '.join(missing)}."
        meta.update(partial=bool(missing), missing_cells=missing, missing_count=len(missing),
                    latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=notice)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C31 workbook: {exc}", meta)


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
        print(meta["month"], meta["returned"], "of", meta["total"], "rows")
        print(meta["notice"])
        for row in data["results"]:
            amount, count = row["nzd_million"], row["committed_loans"]
            print(row["borrower_type"], row["lvr"],
                  "amount unknown" if amount is None else f"NZD {amount:,} million",
                  "loan count unknown" if count is None else f"{count:,} loans", sep=" | ")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
