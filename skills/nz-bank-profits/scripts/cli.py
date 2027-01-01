#!/usr/bin/env python3
"""Canonical Python CLI for nz-bank-profits."""
from __future__ import annotations

import argparse
import html
import json
import unicodedata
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-summary-income-statement-and-related-ratios"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


def plain(text):
    """Fold typography for comparisons, keeping signs and trailing dashes intact."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub(r"(?<=\w)\s*[-\u2010-\u2015\u2212]\s*(?=\w)", " ", text)
    return " ".join(text.casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s20/hs20.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-bank-profits"}
NOTICE = ("RBNZ S20 registered banks. Return on equity covers locally incorporated banks only. "
          "Amounts rounded independently. Revisions and accounting changes can affect comparisons.")
GROUPS = {
    "income": "Income statement",
    "balance": "Balance sheet",
    "returns": "Profit ratios",
    "margin": "Net interest margin",
    "other": "Other ratios",
    "banks": "Registered banks",
}
# Column, section, series ID and measure. The order follows the Data worksheet.
SERIES = [
    ("B", "income", "ISS.QAQA1", "Interest income"),
    ("C", "income", "ISS.QAQB1", "Interest expense"),
    ("D", "income", "ISS.QAQS11", "Net interest income"),
    ("E", "income", "ISS.QAQA2", "Other income"),
    ("F", "income", "ISS.QAQS12", "Total operating income"),
    ("G", "income", "ISS.QAQB2", "Operating expenses"),
    ("H", "income", "ISS.QAQC", "Impaired asset expenses"),
    ("I", "income", "ISS.QAQD1", "Profit before tax"),
    ("J", "income", "ISS.QAQD3", "Profit after tax"),
    ("K", "balance", "ISS.QAQG1", "Total assets"),
    ("L", "balance", "ISS.QAQG11", "Interest-earning assets"),
    ("M", "balance", "ISS.QAQG2", "Total liabilities"),
    ("N", "balance", "ISS.QAQG21", "Interest-bearing liabilities"),
    ("O", "balance", "ISS.QAQF2", "Equity"),
    ("P", "returns", "ISSR.QAQK1", "Return on assets"),
    ("Q", "returns", "ISSR.QLQK2", "Return on equity"),
    ("R", "margin", "ISSR.QAQG", "Interest income to interest-earning assets"),
    ("S", "margin", "ISSR.QAQA", "Interest expense to interest-bearing liabilities"),
    ("T", "margin", "ISSR.QAQC", "Net interest margin"),
    ("U", "other", "ISSR.QAQO4", "Other income to total operating income"),
    ("V", "other", "ISSR.QAQO3", "Other income to total assets"),
    ("W", "other", "ISSR.QAQO2", "Operating expenses to total operating income"),
    ("X", "other", "ISSR.QAQO1", "Operating expenses to total assets"),
    ("Y", "other", "ISSR.QAQO5", "Impaired asset expenses to total operating income"),
    ("Z", "banks", "PBB.QAAY1", "Number of registered banks"),
]
ANNUALISED = {"P", "Q", "R", "S", "T", "V", "X"}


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
                values = cell.findall("{*}v")
                value = (values[0].text or "") if values else None
                require(ref not in data, "Duplicate cell")
                # A bad observation affects only this figure. Keep headers and dates strict.
                kind = "invalid" if len(values) > 1 else cell.get("t", "n")
                if kind == "s" and value is not None:
                    if value.isdecimal() and len(value) <= 10 and int(value) < len(strings):
                        value = strings[int(value)]
                    else:
                        kind = "invalid"
                if kind not in ("n", "s"):
                    require(name == "Data" and re.fullmatch(r"[B-Z](?:[6-9]|[1-9]\d+)", ref),
                            "Unknown Excel value type or bad string reference")
                    value = ""
                if value is None:
                    continue
                data[ref] = value
            return data
        return cells("Data"), cells("Table Description")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, quarter, today):
    data, info = read_book(blob)
    require(plain(info["B2"]) == plain("Registered banks' income statement and related ratios - S20")
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected S20 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future S20 release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete S20 quarter sequence")
    periods = {}
    for i in indexes:
        year, q = divmod(i - 6 + 1, 4)
        year += 1991
        end = date(year, 3 * (q + 1), (31, 30, 30, 31)[q])
        require(excel_date(data["A" + str(i)]) == end, "Inconsistent S20 quarter end")
        periods[f"{year}-Q{q+1}"] = (str(i), end)
    latest = next(reversed(periods))
    require(40 <= (published - periods[latest][1]).days <= 90, "Unexpected lag or missing latest quarter")
    selected = quarter or latest
    if selected not in periods:
        raise InputError(f"Quarter unavailable. Use 1991-Q2 through {latest}")
    index, end = periods[selected]
    columns = {"A", *(entry[0] for entry in SERIES)}
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == columns, "Changed S20 series")
    rows = []
    for col, group, code, label in SERIES:
        heading = data[col + "2"].split(". ", 1)[-1].split(" (")[0]
        unit = "NZDm" if group in ("income", "balance") else "no" if group == "banks" else "%"
        require(data[col + "5"] == code and plain(data[col + "1"]) == plain(GROUPS[group])
                and data[col + "4"] == unit and plain(heading) == plain(label), f"Changed S20 column {col}")
        raw = data.get(col + index, "")
        if not re.fullmatch(r"-?\d+(?:\.\d+)?", raw) or (unit == "no" and (not raw.isdecimal() or int(raw) <= 0)):
            raw = None
        display = {"NZDm": "NZD million", "no": "banks", "%": "%"}[unit]
        if col in ANNUALISED:
            display = "% annualised"
        rows.append(dict(group=group, series=code, measure=label, value=raw, unit=display))
    return published.isoformat(), latest, selected, end.isoformat(), rows


def group_key(text):
    query = plain(text)
    for key, label in GROUPS.items():
        suffix = " ($m)" if key in ("income", "balance") else "" if key == "banks" else " (%)"
        if query in (plain(key), plain(label), plain(label + suffix)):
            return key
    raise InputError(f"Unknown group. Choose from {', '.join(GROUPS)}")


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--quarter", type=lambda s: re.sub(r"[\u2010-\u2015\u2212]", "-", s).upper(),
                        help="Calendar quarter YYYY-Q1 through YYYY-Q4, default latest")
    parser.add_argument("--group", type=group_key, choices=GROUPS,
                        help="Group key or S20 section name. Omit for the full summary")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.quarter is not None and not re.fullmatch("[0-9]{4}-Q[1-4]", args.quarter):
            raise InputError("Supply the calendar quarter as YYYY-Q1 through YYYY-Q4")
        body, _, final_url = nzfetch.fetch_bytes(
            WORKBOOK, timeout=15, max_bytes=500_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(WORKBOOK).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz"
                or final.query not in ("", "download=1")
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ workbook")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, latest, selected, end, rows = parse(body, args.quarter, today)
        results = [r for r in rows if not args.group or args.group == r["group"]]
        meta.update(latest_data=published, workbook_url=WORKBOOK, latest_quarter=latest,
                    quarter=selected, quarter_end=end, total=len(rows), returned=len(results),
                    paging_complete=True, timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 110:
            meta["notice"] += " Possibly stale. This release is over 110 days old. Check for an update."
        missing = [r["series"] for r in results if r["value"] is None]
        require(len(missing) < len(results), "No verifiable observations for selection")
        meta.update(partial=bool(missing), skipped_count=len(missing), skipped=missing)
        if missing:
            meta["notice"] += f" Partial result. Unknown observations ({len(missing)}): " + ", ".join(missing)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify S20 workbook: {exc}", meta)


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
        print(meta["quarter"], meta["returned"], "of", meta["total"], "rows")
        print(meta["notice"])
        for row in data["results"]:
            print(f"{row['measure']} | {row['value'] or 'unknown'} {row['unit']}")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
