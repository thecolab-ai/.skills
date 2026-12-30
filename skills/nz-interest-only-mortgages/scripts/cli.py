#!/usr/bin/env python3
"""Canonical Python CLI for nz-interest-only-mortgages."""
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
from urllib.parse import unquote, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-and-existing-residential-mortgage-lending-by-payment-type"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c32/hc32.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-interest-only-mortgages"}
NOTICE = ("C32 covers monthly new commitments or quarter-end existing mortgage balances. "
          "Interest only includes fixed-limit revolving credit. Owner occupiers include first home buyers. "
          "New interest-only borrower breakdowns exclude business lending. "
          "Percentages are shares above 80% loan-to-valuation ratio within each category. "
          "Totals overlap breakdowns, rounding can affect sums and data can be revised.")
COLUMNS = {"new": "BCDEFGHIJKLMNO", "existing": "PQRSTU"}
# B and E repeat the same total under different breakdowns.
HEADINGS = {
    "B": ("New lending by payment type", "A1. Total (A2+A3)", "NZDm", "LVRN.MMB1.AA"),
    "C": ("New lending by payment type", "A2. Interest only (incl revolving credit)", "NZDm", "LVRN.MMM1.AC"),
    "D": ("New lending by payment type", "A3. Principal and interest", "NZDm", "LVRN.MMM31.AA"),
    "E": ("New lending by borrower type", "B1. Total (B2+B3+B4)", "NZDm", "LVRN.MMB1.AA"),
    "F": ("New lending by borrower type", "B2. Owner occupiers (incl first home buyers)", "NZDm", "LVRN.MMB1.AC"),
    "G": ("New lending by borrower type", "B3. Investors", "NZDm", "LVRN.MMB1.AN"),
    "H": ("New lending by borrower type", "B4. Business purposes", "NZDm", "LVRN.MMB1.AP"),
    "I": ("New lending: Share higher than 80% LVR", "C1. Total", "%", "LVRN.MMB3.BA"),
    "J": ("New lending: Share higher than 80% LVR", "C2. Interest only (incl revolving credit)", "%", "LVRN.MMM13.BA"),
    "K": ("New lending: Share higher than 80% LVR", "C3. Principal and interest", "%", "LVRN.MMM33.BA"),
    "L": ("New lending: Interest only", "D1. Owner occupiers (incl first home buyers)", "NZDm", "LVRN.MMM1.AC2"),
    "M": ("New lending: Interest only", "D2. Investor", "NZDm", "LVRN.MMM1.AN"),
    "N": ("New lending: Share of interest only higher than 80% LVR", "E1. Owner occupiers (incl first home buyers)", "%", "LVRN.MMM13.BC"),
    "O": ("New lending: Share of interest only higher than 80% LVR", "E2. Investors", "%", "LVRN.MMM13.BN"),
    "P": ("Existing lending", "F1. Total (F2+F3)", "NZDm", "LVRP.QMF2.A"),
    "Q": ("Existing lending", "F2. Interest only (incl revolving credit)", "NZDm", "LVRP.QMP0.AA"),
    "R": ("Existing lending", "F3. Principal and interest", "NZDm", "LVRP.QMP3.A"),
    "S": ("Existing lending: Share higher than 80% LVR", "G1. Total", "%", "LVRP.QMF23.BA"),
    "T": ("Existing lending: Share higher than 80% LVR", "G2. Interest only (incl revolving credit)", "%", "LVRP.QMP03.BA"),
    "U": ("Existing lending: Share higher than 80% LVR", "G3. Principal and interest", "%", "LVRP.QMP33.BA"),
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
                require(ref not in data, "Duplicate cell")
                if (name == "Data" and re.fullmatch(r"[B-U](?:[6-9]|[1-9]\d+)", ref)
                        and cell.get("t", "n") not in ("n", "s")):
                    # An Excel error is an unreadable observation, not a numeric balance.
                    data[ref] = ""
                    continue
                if value is None:
                    continue
                if cell.get("t") == "s":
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


def parse(blob, view, month, today):
    data, info = read_book(blob)
    require(info["B2"] == "New and existing residential mortgage lending by payment type - C32"
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected C32 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C32 release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C32 month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest C32 month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C32 month end")
        if view == "new" or day.month % 3 == 0:
            months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(day == date(2015, 6, 30) and months, "Changed C32 start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for {view}. Range {min(months)} to {latest}")
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == set(HEADINGS) | {"A"},
            "Changed C32 columns")
    results, observed = [], {}
    for col in COLUMNS[view]:
        header = tuple(data[col + i] for i in "1245")
        require(header == HEADINGS[col], f"Changed C32 heading, unit or series at {col}")
        group, label, unit, series = header
        raw = data.get(col + months[selected], "")
        value = None
        if unit == "NZDm" and re.fullmatch("[0-9]{1,10}", raw):
            value = int(raw)
        if unit == "%" and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?", raw) and float(raw) <= 100:
            value = float(raw)
        if value is not None:
            require(observed.setdefault(series, value) == value, f"Conflicting C32 totals for {series}")
        results.append(dict(group=group, label=label, series=series, value=value,
                            unit="NZD million" if unit == "NZDm" else "%"))
    return published.isoformat(), latest, selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest in selected series")
    parser.add_argument("view", choices=COLUMNS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        if args.view == "existing" and args.month and args.month[-2:] not in ("03", "06", "09", "12"):
            raise InputError("Existing mortgage balances require a quarter-end month (03, 06, 09 or 12)")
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
        published, latest, selected, rows = parse(body, args.view, args.month, today)
        total = len(rows)
        unknown = [r["label"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), "No readable C32 observations for selection")
        meta.update(partial=bool(unknown), missing_labels=unknown, missing_count=len(unknown))
        meta.update(view=args.view, latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C32 workbook: {exc}", meta)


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
        print(meta["month"], meta["returned"], "of", meta["total"], "rows (complete workbook)")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial results. Unknown values", meta["missing_count"], *meta["missing_labels"])
        print("Group | Measure | Value | Unit")
        for r in data["results"]:
            value = r["value"]
            print(r["group"], r["label"],
                  "unknown" if value is None else value, r["unit"], sep=" | ")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
