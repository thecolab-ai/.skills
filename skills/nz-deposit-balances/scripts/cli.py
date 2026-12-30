#!/usr/bin/env python3
"""Canonical Python CLI for nz-deposit-balances."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-liabilities-deposits-by-size-value"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


TABLES = {
    "value": ("S45", SOURCE_URL, "NZDm", "NZD million", "BSDA.MAD7A"),
    "accounts": ("S46", SOURCE_URL.removesuffix("value") + "number", "no", "accounts", "BSDA.MAD8A"),
}
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-deposit-balances"}
NOTICE = ("NZD account balances at month end. Counts are accounts, not customers. Includes residents and "
          "non-residents. Excludes nil balances and foreign currency. Totals overlap bands. "
          "Figures may be rounded, reclassified or revised.")
PRODUCTS = {"transaction": ("2", "Transaction balances"), "savings": ("3", "Savings balances"),
            "term": ("9", "Term deposit balances")}
SECTORS = {"combined": "", "household": "12", "other": "39"}
BANDS = {"A": "$0 - 1,000", "B": "$1,001 - 10,000", "C": "$10,001 - 50,000",
         "D": "$50,001 - 100,000", "E": "$100,001 - 250,000",
         "F": "$250,001 - 1,000,000", "G": "$1,000,001 - 5,000,000", "H": "$5m+"}


def series_index(prefix):
    result = {}
    for product, (code, group) in PRODUCTS.items():
        result[prefix + code] = (product, "combined", group, "Total")
        for sector in ("household", "other"):
            name = sector.title() + " " + ("term deposits" if product == "term" else group.lower())
            series = prefix + code + SECTORS[sector]
            result[series] = (product, sector, name, "Total")
            for key, label in BANDS.items():
                if product == "term":
                    if key == "B":
                        continue
                    if key == "A":
                        key, label = "AB", "$0 - 10,000"
                result[series + "." + key] = (product, sector, name, label)
    return result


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
                if (name == "Data" and re.fullmatch(r"[A-Z]{1,2}(?:[6-9]|[1-9]\d+)", ref)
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


def parse(blob, metric, month, today):
    table, _, unit, unit_name, prefix = TABLES[metric]
    kind = "value" if metric == "value" else "number"
    data, info = read_book(blob)
    require(info["B2"] == f"Banks: Liabilities - Deposits by size ({kind}) - {table}"
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", f"Unexpected {table} workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future deposit release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete deposit month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest deposit month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected deposit month end")
        months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(day == date(2017, 11, 30) and months, "Changed deposit start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for deposit. Range {min(months)} to {latest}")
    columns = {key[:-1]: value for key, value in data.items() if re.fullmatch("[A-Z]+5", key) and key != "A5"}
    expected = series_index(prefix)
    require(len(columns) == len(expected) and set(columns.values()) == expected.keys(), "Changed deposit series")
    results = []
    for col, series in columns.items():
        product, sector, group, band = expected[series]
        require(data[col + "1"] == group and data[col + "2"] == band and data[col + "4"] == unit,
                f"Check deposit heading, band or unit at {col}")
        raw = data.get(col + months[selected], "")
        value = int(raw) if re.fullmatch("[0-9]{1,12}", raw) else None
        results.append(dict(product=product, sector=sector, group=group, band_nzd=band, series=series,
                            value=value, unit=unit_name))
    return published.isoformat(), latest, selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("metric", choices=TABLES)
    parser.add_argument("--month", help="YYYY-MM, default latest")
    parser.add_argument("--type", choices=PRODUCTS)
    parser.add_argument("--sector", choices=SECTORS)
    parser.add_argument("--json", action="store_true")
    source = TABLES.get(argv[0], TABLES["value"])[1] if argv else SOURCE_URL

    def metadata():
        return provenance(source, PUBLISHER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        table, source, *_ = TABLES[args.metric]
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        name = table.lower()
        url = f"https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/{name}/h{name}.xlsx"
        body, _, final_url = nzfetch.fetch_bytes(
            url, timeout=15, max_bytes=500_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(url).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz"
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ workbook")
        today = datetime.now(NZ).date()
        published, latest, selected, rows = parse(body, args.metric, args.month, today)
        rows = [r for r in rows if (not args.type or args.type == r["product"])
                and (not args.sector or args.sector == r["sector"])]
        unknown = [r["series"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), f"No readable {table} observations for selection")
        meta = metadata()
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown),
                    metric=args.metric, table=table, latest_data=published, workbook_url=url,
                    latest_month=latest, month=selected, total=len(rows), returned=len(rows),
                    paging_complete=True, timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", metadata(), retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify deposit workbook: {exc}", metadata())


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
        print(meta["month"], meta["returned"], "of", meta["total"], "selected series (complete workbook)")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial results. Unknown values", meta["missing_count"], *meta["missing_series"])
        print("Group | NZD balance band | Value | Unit")
        for r in data["results"]:
            value = r["value"]
            print(r["group"], r["band_nzd"],
                  "unknown" if value is None else value, r["unit"], sep=" | ")
        print(meta["workbook_url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
