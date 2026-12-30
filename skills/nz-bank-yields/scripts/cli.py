#!/usr/bin/env python3
"""Canonical Python CLI for nz-bank-yields."""
from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, date, timedelta
from io import BytesIO
from decimal import Decimal
from zipfile import ZipFile, BadZipFile
import zlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

PAGE = "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/"
PRODUCTS = {
    "loans": ("B6", "yields-on-loans", "Yields on bank loans - B6"),
    "deposits": ("B7", "costs-of-deposits", "Costs of bank deposits - B7"),
}
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/b/{0}/h{0}.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-bank-yields"}
NOTICE = ("Registered bank weighted averages, percent per annum based on monthly interest income "
          "or expenses and outstanding balances. Individual bank and new customer rates unknown. "
          "Figures may be revised.")
FIELDS = {
    "loans": (
        ("Housing lending", "A1. Yield on residential mortgage loans (Total)", "INRY.MAA145"),
        ("Housing lending", "A2. Yield on residential mortgage loans (Floating)", "INRY.MAA1451"),
        ("Housing lending", "A3. Yield on residential mortgage loans (Fixed)", "INRY.MAA1452"),
        ("Business lending", "B1. Yield on total business loans", "INRY.MAA1463"),
    ),
    "deposits": (
        ("Costs of bank deposits", "A1. Cost of total deposits", "INRY.MAB11"),
        ("Costs of bank deposits", "A2. Cost of savings (call) accounts", "INRY.MAB113"),
        ("Costs of bank deposits", "A3. Cost of term deposits", "INRY.MAB114"),
    ),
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
            require(sheet.get("state", "visible") == "visible", "Hidden RBNZ sheet")
            target = links[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "Unexpected sheet path")
            data = {}
            seen = set()
            table = xml(target)
            hidden = []
            for col in table.findall("{*}cols/{*}col"):
                if col.get("hidden", "0") not in ("0", "false"):
                    low, high = int(col.attrib["min"]), int(col.attrib["max"])
                    require(1 < low <= high, "Hidden RBNZ labels or invalid column bounds")
                    hidden.append(range(low, high + 1))
            rows = table.findall("{*}sheetData/{*}row")
            if name == "Data":
                require(rows and rows[-1].get("hidden", "0") in ("0", "false"), "Hidden final data row")
            for cell in (c for row in rows if row.get("hidden", "0") in ("0", "false")
                         for c in row.findall("{*}c")):
                ref = cell.attrib["r"]
                # Even blank cells count when checking for duplicate addresses.
                values = cell.findall("{*}v")
                ambiguous = ref in seen or len(values) > 1
                seen.add(ref)
                if ambiguous:
                    require(name == "Data" and re.fullmatch(r"[B-Z](?:[6-9]|[1-9][0-9]+)", ref),
                            "Ambiguous workbook cell")
                    data[ref] = ""
                    continue
                value = values[0].text if values else None
                if value is None:
                    continue
                # Body cells must be numeric. Do not dereference a bad text
                # index in one rate and lose the other series.
                numeric = (name == "Data" and re.fullmatch(r"[A-Z]+(?:[6-9]|[1-9][0-9]+)", ref))
                if cell.get("t") == "s" and not numeric:
                    require(value.isdigit(), "Bad shared string")
                    value = strings[int(value)]
                elif cell.get("t", "n") != "n":
                    value = ""
                data[ref] = value
            return data, hidden
        return cells("Data"), cells("Table Description")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, product, month, today):
    code, _, title = PRODUCTS[product]
    (data, hidden), (info, info_hidden) = read_book(blob)
    require(not any(2 in span for span in info_hidden) and info["B1"] == PUBLISHER and info["B2"] == title
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", f"Unexpected {code} workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future {code} release {published}")
    # RBNZ publishes roughly five weeks after the month end.
    prior = published.replace(day=1) - timedelta(days=1)
    latest = prior.replace(day=1) - timedelta(days=1)
    expected = (latest.year - 2017) * 12 + latest.month
    fields = FIELDS[product]
    columns = "BCDE"[:len(fields)]
    require({k for k in data if re.fullmatch("[A-Z]+5", k)} == {c + "5" for c in "A" + columns},
            "Changed set of bank series")
    require(len([key for key in data if re.fullmatch("A[0-9]+", key) and int(key[1:]) >= 6]) == expected,
            "Incomplete month count or new release lag")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in range(expected + 5, 5, -1):
        require(excel_date(data["A" + str(i)]) == day, "Incomplete reporting month sequence")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    if not index:
        raise InputError(f"Month unavailable for {code}. Range 2017-01 to {latest:%Y-%m}")
    results, skipped = [], []
    for pos, (col, (group, label, series)) in enumerate(zip(columns, fields, strict=True), 2):
        require(data[col + "5"] == series and data[col + "4"] == "%pa"
                and data[col + "1"] == group and data[col + "2"] == label,
                f"{code} heading, identifier or unit changed")
        raw = data.get(col + index)
        if any(pos in span for span in hidden) or not re.fullmatch(r"-?[0-9]{1,2}(?:\.[0-9]{1,18})?", raw or ""):
            skipped.append(f"{series} {label} hidden, missing or invalid")
            continue
        value = Decimal(raw)
        if abs(round(value, 2) - value) >= Decimal("1e-10") or (value and not round(value, 2)):
            skipped.append(f"{series} {label} unexpected precision")
            continue
        results.append(dict(series=series, group=group, label=label, rate_percent_pa=float(round(value, 2))))
    require(results, "No verifiable rates")
    return published.isoformat(), latest.isoformat()[:7], selected, results, skipped


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("product", type=option, choices=PRODUCTS)
    parser.add_argument("--month", type=option, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--json", action="store_true")
    args = argparse.Namespace(product=None)

    def metadata():
        path = PRODUCTS[args.product][1] if args.product in PRODUCTS else ""
        return provenance(PAGE + path, PUBLISHER, licence=LICENCE)

    try:
        parser.parse_args(argv, namespace=args)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        code = PRODUCTS[args.product][0]
        url = WORKBOOK.format(code.lower())
        body, _, final_url = nzfetch.fetch_bytes(
            url, timeout=15, max_bytes=500_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(url).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz"
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ workbook")
        meta = metadata()
        today = datetime.now(NZ).date()
        published, latest, selected, rows, skipped = parse(body, args.product, args.month, today)
        meta.update(table=code, latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, product=args.product,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", metadata(), retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify bank workbook: {exc}", metadata())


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
        print(meta["table"], meta["product"], meta["month"], meta["returned"], "of", meta["total"], "series")
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        print(meta["notice"])
        for row in data["results"]:
            value = row["rate_percent_pa"]
            print(row["series"], row["label"], f"{value:.2f}% p.a.")
        print(meta["workbook_url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
