#!/usr/bin/env python3
"""Canonical Python CLI for nz-credit-card-balances."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-balances"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


BASE = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c12/hc12-"
FILES = {"month-end": "month-end.xlsx", "daily-average": "daily-average-balances.xlsx"}
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-credit-card-balances"}
NOTICE = ("C12 balances in NZD millions. Rates in percent per annum, utilisation in percent. "
          "Values can be revised and may not add due to rounding. The two tables can cover different months.")
# Data column, CRCD identifier suffix, unit, first observation and output label.
MEASURES = {
    "month-end": [
        ("B", "MOA02", "NZDm", "1981-01", "Total advances outstanding"),
        ("F", "MOA52", "NZDm", "2007-07", "Advances 90 days past due"),
        ("G", "MOI01", "%pa", "1992-06", "Standard credit card interest rate (simple average)"),
        ("H", "MOA40", "NZDm", "1991-04", "Total credit limits"),
        ("J", "MOA42", "%", "2007-04", "Credit limit utilisation"),
        ("K", "MOA01", "NZDm", "2000-08", "Deposit balances"),
    ],
    "daily-average": [
        ("B", "MOA20", "NZDm", "2000-07", "Total personal advances outstanding"),
        ("F", "MOA21", "NZDm", "2000-07", "Personal interest-bearing advances outstanding"),
        ("J", "MOA22", "NZDm", "2000-07", "Personal non-interest bearing advances outstanding"),
        ("N", "MOI20", "%pa", "2000-07", "Weighted average rate on interest-bearing personal advances"),
        ("O", "MOI21", "%pa", "2000-07", "Weighted average effective rate on all personal advances"),
    ],
}

EXTRA_MEASURES = {
    "month-end": [
        ("C", "MOA02.ns", "NZDm s.a.", "1981-01", "Total advances, seasonally adjusted"),
        ("D", "MOA02.nsy", "% s.a.", "1982-01", "Total advances, annual change"),
        ("E", "MOA02.nsm", "% s.a.", "1981-02", "Total advances, monthly change"),
        ("I", "MOA40.nay", "%", "1992-04", "Total credit limits, annual change"),
        ("L", "MOA01.ns", "NZDm s.a.", "2000-08", "Deposit balances, seasonally adjusted"),
        ("M", "MOA01.nsy", "% s.a.", "2001-08", "Deposit balances, annual change"),
        ("N", "MOA01.nsm", "% s.a.", "2000-09", "Deposit balances, monthly change"),
    ],
    "daily-average": [
        ("C", "MOA20.ns", "NZDm s.a.", "2000-07", "Total personal advances, seasonally adjusted"),
        ("D", "MOA20.nsy", "% s.a.", "2001-07", "Total personal advances, annual change"),
        ("E", "MOA20.nsm", "% s.a.", "2000-08", "Total personal advances, monthly change"),
        ("G", "MOA21.ns", "NZDm s.a.", "2000-07", "Interest-bearing personal advances, seasonally adjusted"),
        ("H", "MOA21.nsy", "% s.a.", "2001-07", "Interest-bearing personal advances, annual change"),
        ("I", "MOA21.nsm", "% s.a.", "2000-08", "Interest-bearing personal advances, monthly change"),
        ("K", "MOA22.ns", "NZDm s.a.", "2000-07", "Non-interest-bearing personal advances, seasonally adjusted"),
        ("L", "MOA22.nsy", "% s.a.", "2001-07", "Non-interest-bearing personal advances, annual change"),
        ("M", "MOA22.nsm", "% s.a.", "2000-08", "Non-interest-bearing personal advances, monthly change"),
    ],
}


def option(text):
    """Match pasted labels while keeping canonical option values in results."""
    text = re.sub(r"""["'`´ʻʼ‘-‟′-‶＇]""", "", html.unescape(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[\s‐-―−]+", "-", text.strip().casefold())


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
            require(sheet.get("state", "visible") == "visible", "Hidden workbook sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            seen = set()
            table = xml(target)
            hidden = set()
            for col in table.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 < low <= high, "Hidden labels or invalid column bounds")
                    hidden.update(chr(64 + i) for i in range(low, min(high, 26) + 1))
            for cell in (c for row in table.findall("{*}sheetData/{*}row")
                         if row.get("hidden", "0") in ("0", "false") for c in row.findall("{*}c")):
                ref = cell.attrib["r"]
                # Even blank cells count when checking for duplicate addresses.
                values = cell.findall("{*}v")
                ambiguous = ref in seen or len(values) > 1
                seen.add(ref)
                if name == "Data" and re.fullmatch(r"[B-Z](?:[6-9]|[1-9][0-9]+)", ref):
                    if ambiguous or ref[0] in hidden or cell.get("t", "n") != "n":
                        data[ref] = ""
                        continue
                elif name != "Data" and ref[0] in hidden:
                    continue
                else:
                    require(not ambiguous, "Ambiguous workbook cell")
                value = values[0].text if values else None
                if value is None:
                    continue
                if cell.get("t") == "e":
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


def parse(blob, basis, month, today, all_measures=False):
    data, info = read_book(blob)
    daily = basis == "daily-average"
    title = "personal card balances outstanding" if daily else "business and personal balances outstanding"
    require(info["B1"] == PUBLISHER and title in info["B2"] and info["B2"].endswith("C12")
            and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected C12 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C12 release {published}")
    latest = published.replace(day=1) - timedelta(days=1)
    if daily:
        latest = latest.replace(day=1) - timedelta(days=1)
    first = date(2000, 7, 31) if daily else date(1981, 1, 31)
    expected = (latest.year - first.year) * 12 + latest.month - first.month + 1
    require(len([key for key in data if re.fullmatch("A[0-9]+", key) and int(key[1:]) >= 6]) == expected,
            "Incomplete month count or new release lag")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in range(expected + 5, 5, -1):
        require(excel_date(data["A" + str(i)]) == day, "Incomplete C12 month sequence")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    if not index:
        raise InputError(f"Month unavailable for {basis}. Range {first:%Y-%m} to {latest:%Y-%m}")
    results = []
    measures = MEASURES[basis] + (EXTRA_MEASURES[basis] if all_measures else [])
    for col, code, unit, start, label in measures:
        series = "CRCD." + code
        require(data[col + "5"] == series and data[col + "4"] == unit, "C12 identifier or unit changed")
        raw = data.get(col + index)
        if selected < start:
            require(not raw, "Earlier C12 observations need review")
            value = None
        else:
            change = unit == "% s.a." or code == "MOA40.nay"
            value = float(raw) if raw and re.fullmatch(r"-?[0-9]{1,7}(?:\.[0-9]+)?", raw) else None
            lower = -100 if change else 0
            upper = 100 if unit.startswith("%") and not change else 1_000_000
            if value is not None and not lower <= value <= upper:
                value = None
        results.append(dict(series=series, measure=label, unit=unit, value=value, available_from=start))
    return published.isoformat(), latest.isoformat()[:7], selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--basis", type=option, choices=FILES, default="month-end")
    parser.add_argument("--all-measures", action="store_true",
                        help="Include seasonally adjusted balances, changes and month-end credit limit growth")
    parser.add_argument("--month", type=option, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        url = BASE + FILES[args.basis]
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
        published, latest, selected, rows = parse(body, args.basis, args.month, today, args.all_measures)
        meta.update(latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    population="Personal only" if args.basis == "daily-average" else "Business and personal",
                    basis=args.basis, total=len(rows), returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", partial=any(r["value"] is None for r in rows), notice=NOTICE)
        if args.basis == "month-end":
            meta["notice"] += " The standard rate is a simple average for personal classic cards only."
        if args.all_measures:
            meta["notice"] += " The s.a. units mark seasonally adjusted balances and percentage changes."
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        missing = [r["series"] for r in rows if r["value"] is None]
        meta.update(missing_count=len(missing), missing_series=missing)
        require(len(missing) < len(rows), "No verifiable observations for selection")
        if missing:
            meta["notice"] += f" Partial result. Unknown observations ({len(missing)}): " + ", ".join(missing)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C12 workbook: {exc}", meta)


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
        print(meta["month"], meta["population"], meta["basis"], meta["returned"], "measures")
        print(meta["notice"])
        for row in data["results"]:
            value = row["value"] if row["value"] is not None else "unavailable"
            print(row["series"], row["measure"], value, row["unit"])
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
