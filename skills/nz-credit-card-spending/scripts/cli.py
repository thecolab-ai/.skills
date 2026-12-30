#!/usr/bin/env python3
"""Canonical Python CLI for nz-credit-card-spending."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-spending"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c13/hc13-{view}-in-nz.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-credit-card-spending"}
NOTICE = ("C13 credit and charge card billings include cash advances and exclude interest. "
          "Amounts in NZD millions. Changes use seasonally adjusted data. Published totals "
          "can differ from rounded components. Subject to revision. Dashes mean unavailable.")
VIEWS = {
    "used": (date(1993, 12, 31), [
        ("New Zealand issued cards", "10"), ("Overseas issued cards", "20"),
        ("Total billings in New Zealand", "02")]),
    "issued": (date(1981, 1, 31), [
        ("Domestic billings", "10"), ("Overseas billings", "11"),
        ("Total billings on New Zealand cards", "03")]),
}
FIELDS = [
    ("actual_nzd_million", "Actual", "NZDm", ""),
    ("adjusted_nzd_million", "Seasonally adjusted", "NZDm s.a.", ".ns"),
    ("annual_change_adjusted_pct", "Annual percentage change", "% s.a.", ".nsy"),
    ("monthly_change_adjusted_pct", "Monthly percentage change", "% s.a.", ".nsm"),
]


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


def parse(blob, view, month, today):
    data, info = read_book(blob)
    require(info["B2"] == f"Credit card statistics: amounts financed on cards {view} in New Zealand - C13"
            and info["B1"] == PUBLISHER
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", "Unexpected C13 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C13 release {published}")
    first, groups = VIEWS[view]
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C13 month sequence")
    latest = excel_date(data[f"A{indexes[-1]}"])
    require(15 <= (published - latest).days <= 38, "Unexpected lag or missing latest C13 month")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C13 month end")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(excel_date(data["A6"]) == first, "Changed C13 start month")
    if not index:
        raise InputError(f"Month unavailable for C13. Range {first:%Y-%m} to {latest:%Y-%m}")
    columns = "ABCDEFGHIJKLM"
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == set(columns), "Changed C13 series")
    results, missing, missing_series = [], [], []
    for group, (heading, series) in enumerate(groups):
        row = dict(basis=f"Cards {view} in New Zealand", group=heading, partial=False)
        for pos, (field, label, unit, suffix) in enumerate(FIELDS):
            col = columns[1 + group * 4 + pos]
            title = f"{'ABC'[group]}{pos + 1}. {label}"
            if col == "J":
                title += " (A1+B1)"
            require(data[col + "1"] == heading and data[col + "2"] == title
                    and data[col + "4"] == unit and data[col + "5"] == "CRCD.MOB" + series + suffix,
                    f"Changed C13 column {col}")
            raw = data.get(col + index)
            pattern = r"[0-9]+" if pos < 2 else r"-?[0-9]+(?:\.[0-9]+)?"
            value = None
            if raw and len(raw) <= 64 and re.fullmatch(pattern, raw):
                value = int(raw) if pos < 2 else float(raw)
            # Non-negative billings can fall by at most 100 percent.
            if value is None or value < -100:
                missing.append(col + index)
                missing_series.append(data[col + "5"])
                value = None
                row["partial"] = True
            row[field] = value
        results.append(row)
    require(len(missing) < len(groups) * len(FIELDS), "No usable C13 observations")
    return published.isoformat(), latest.isoformat()[:7], selected, results, missing, missing_series


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", type=option, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--view", type=option, choices=VIEWS, default="used", help="Cards used or issued in NZ")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        url = WORKBOOK.format(view=args.view)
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
        published, latest, selected, rows, missing, series = parse(body, args.view, args.month, today)
        total = len(rows)
        notice = NOTICE
        if missing:
            notice += f" Partial month. Unknown observations ({len(missing)})"
            for row in rows:
                gaps = [label for field, label, *_ in FIELDS if row[field] is None]
                if gaps:
                    notice += f". {row['group']} ({', '.join(gaps)})"
            notice += f". Cells {', '.join(missing)}."
        meta.update(view=args.view, partial=bool(missing), missing_cells=missing,
                    missing_count=len(missing), missing_series=series)
        meta.update(latest_data=published, workbook_url=url, latest_month=latest, month=selected,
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
        return error_envelope(6, f"Cannot verify C13 workbook: {exc}", meta)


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
        print(meta["month"], meta["returned"], "of", meta["total"], "groups")
        print(meta["notice"])
        print(data["results"][0]["basis"], "| Actual | Adjusted | Annual change % | Monthly change %")
        for row in data["results"]:
            print(" | ".join([row["group"], *[
                "—" if row[key] is None else str(row[key]) for key, *_ in FIELDS]]))
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
