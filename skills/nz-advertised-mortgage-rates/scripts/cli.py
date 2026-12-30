#!/usr/bin/env python3
"""Canonical Python CLI for nz-advertised-mortgage-rates."""
from __future__ import annotations

import argparse
import html
import json
import unicodedata
import re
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
    "standard": ("B20", "%20new-residential-mortgage-standard-interest-rates", date(2004, 12, 31)),
    "special": ("B21", "new-residential-mortgage-special-interest-rates", date(2017, 1, 31)),
}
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


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/b/{0}/h{0}.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-advertised-mortgage-rates"}
NOTICE = ("Month-end simple averages of advertised new borrower first mortgage rates, percent per annum. "
          "Standard excludes conditional discounts. Special rates require lender criteria. "
          "Individual offers and negotiated rates unknown. Figures may be revised.")
FIXED = ("6 months", "1 year", "18 months", "2 years", "3 years", "4 years", "5 years")
FIELDS = {
    "standard": dict(zip(("Floating", "Capped", *FIXED),
                         ("MTGE.MBI.F", "MTGE.MBI.H", "MTGE.MBI.T07", "MTGE.MBI.T09", "INRL.MAL1.D18",
                          "MTGE.MBI.T10", "MTGE.MBI.T11", "MTGE.MBI.T12", "MTGE.MBI.T13"), strict=True)),
    "special": {term: "INRL.MAL2." + suffix
                for term, suffix in zip(FIXED, ("C6", "D1", "D18", "D2", "D3", "D4", "D5"), strict=True)},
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


def parse(blob, product, month, today):
    code, _, first = PRODUCTS[product]
    data, info = read_book(blob)
    require(plain(info["B2"]) == plain(f"New residential mortgage {product} interest rates - {code}")
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", f"Unexpected {code} workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future {code} release {published}")
    latest = published.replace(day=1) - timedelta(days=1)
    expected = (latest.year - first.year) * 12 + latest.month - first.month + 1
    fields = FIELDS[product]
    columns = "BCDEFGHIJ"[:len(fields)]
    require({k for k in data if re.fullmatch("[A-Z]+5", k)} == {c + "5" for c in "A" + columns},
            "Changed set of mortgage series")
    require(len([key for key in data if re.fullmatch("A[0-9]+", key) and int(key[1:]) >= 6]) == expected,
            "Incomplete month count or new release lag")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in range(expected + 5, 5, -1):
        require(excel_date(data["A" + str(i)]) == day, "Incomplete mortgage month sequence")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    if not index:
        raise InputError(f"Month unavailable for {code}. Range {first:%Y-%m} to {latest:%Y-%m}")
    results, skipped = [], []
    group = f"New {product} residential mortgage interest rates (average % end of month)"
    for col, (term, series) in zip(columns, fields.items(), strict=True):
        require(data[col + "5"] == series and data[col + "4"] == "%pa"
                and plain(data[col + "1"]) == plain(group)
                and plain(data[col + "2"]) == plain(term),
                f"{code} term, series identifier or unit changed")
        raw = data.get(col + index)
        if raw is None and product == "standard" and (
                (term == "Capped" and selected > "2006-11") or (term == "18 months" and selected < "2017-01")):
            results.append(dict(series=series, term=term, rate_percent_pa=None, availability="not published"))
            continue
        if not raw or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?", raw):
            skipped.append(f"{series} {term} missing or invalid rate")
            continue
        value = Decimal(raw)
        if value > 100 or (value and value < Decimal("0.0099999999")) or abs(round(value, 2) - value) >= Decimal("1e-10"):
            skipped.append(f"{series} {term} unexpected precision or range")
            continue
        results.append(dict(series=series, term=term, rate_percent_pa=float(round(value, 2)), availability="published"))
    require(any(r["rate_percent_pa"] is not None for r in results), "No verifiable rates")
    return published.isoformat(), latest.isoformat()[:7], selected, results, skipped


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("product", type=plain, choices=PRODUCTS)
    parser.add_argument("--month", type=lambda s: re.sub(r"[\u2010-\u2015\u2212]", "-", s),
                        help="YYYY-MM, default latest in selected series")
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
                or final.query not in ("", "download=1")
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
        return error_envelope(6, f"Cannot verify mortgage workbook: {exc}", metadata())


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
            print(row["series"], row["term"], "not published" if value is None else f"{value:.2f}% p.a.")
        print(meta["workbook_url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
