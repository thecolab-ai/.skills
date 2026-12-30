#!/usr/bin/env python3
"""Canonical Python CLI for nz-sector-lending."""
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
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/registered-banks-and-non-bank-lending-institutions-sector-lending"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c5/hc5.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-sector-lending"}
NOTICE = ("C5 month-end sector lending. Amounts in NZD millions. Annual growth in percent, adjusted "
          "for series breaks. Totals overlap components. Agriculture has no lender split. "
          "Earlier months have fewer series. Figures may be rounded or revised.")
SECTORS = ("housing", "consumer", "combined", "business", "agriculture")
# Series ID, sector filter, source group, line label. Validate all three header rows and units.
SERIES = {
    "CRDS.MALP1": ("housing", "Housing", "A. Total (A1+A2)"),
    "BSPA.MAM1A4.P1": ("housing", "Housing", "A1. Registered banks"),
    "CRD.MNA311": ("housing", "Housing", "A2. Non-bank lending institutions"),
    "CRDS.MALP2": ("consumer", "Personal consumer", "B. Total (B1+B2)"),
    "BSPA.MAN1A4.P2": ("consumer", "Personal consumer", "B1. Registered banks"),
    "CRD.MNA321": ("consumer", "Personal consumer", "B2. Non-bank lending institutions"),
    "CRDS.MALP0": ("combined", "Housing & personal consumer", "C. Total (C1+C2)"),
    "BSPA.MALA4.P0": ("combined", "Housing & personal consumer", "C1. Registered banks"),
    "CRD.MNA301": ("combined", "Housing & personal consumer", "C2. Non-bank lending institutions"),
    "CRDS.MALP3": ("business", "Business", "D. Total (D1+D2)"),
    "BSPA.MALA4.P3": ("business", "Business", "D1. Registered banks"),
    "CRD.MNA201": ("business", "Business", "D2. Non-bank lending institutions"),
    "CRDS.MALP4": ("agriculture", "Agriculture", "E. Total"),
    "CRDS.MALP1.ay": ("housing", "Annual growth rate", "F1. Housing"),
    "CRDS.MALP2.ay": ("consumer", "Annual growth rate", "F2. Personal consumer"),
    "CRDS.MALP0.ay": ("combined", "Annual growth rate", "F3. Housing and personal consumer"),
    "CRDS.MALP3.ay": ("business", "Annual growth rate", "F4. Business"),
    "CRDS.MALP4.ay": ("agriculture", "Annual growth rate", "F5. Agriculture"),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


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
    require(info["B2"] == "Sector lending (registered banks and non-bank lending institutions) - C5"
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected C5 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C5 release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C5 month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest C5 month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C5 month end")
        months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(day == date(1990, 11, 30) and months, "Changed C5 start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for C5. Range {min(months)} to {latest}")
    columns = {key[:-1]: value for key, value in data.items() if re.fullmatch("[A-Z]+5", key) and key != "A5"}
    require(len(columns) == len(SERIES) and set(columns.values()) == SERIES.keys(), "Changed C5 series")
    results = []
    for col, series in columns.items():
        sector, group, label = SERIES[series]
        growth = group == "Annual growth rate"
        require(data[col + "1"] == group and data[col + "2"] == label
                and data[col + "4"] == ("%" if growth else "NZDm"), f"Check C5 column {col}")
        raw = data.get(col + months[selected], "")
        if growth:
            value = None
            if re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]+)?", raw):
                rate = float(raw)
                if abs(rate - round(rate, 1)) < 1e-10:
                    value = round(rate, 1)
        else:
            value = int(raw) if re.fullmatch("[0-9]{1,12}", raw) else None
        results.append(dict(sector=sector, group=group, label=label, series=series,
                            value=value, unit="%" if growth else "NZD million"))
    return published.isoformat(), latest, selected, results


def sector_name(text):
    names = {"personal consumer": "consumer", "housing & personal consumer": "combined",
             "housing and personal consumer": "combined"}
    key = plain(text).removesuffix(" ($m)")
    return names.get(key, key)


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest in selected series")
    parser.add_argument("--sector", type=sector_name, choices=SECTORS, help="Sector key or C5 sector heading")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        if args.sector in ("housing", "consumer", "business") and args.month and args.month < "1998-06":
            raise InputError("Selected sector begins in 1998-06")
        url = WORKBOOK
        body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=500_000, headers=HEADERS,
                                             browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        if final not in (url, url + "?download=1"):
            raise ValueError("Unexpected workbook redirect")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, latest, selected, rows = parse(body, args.month, today)
        rows = [r for r in rows if not args.sector or r["sector"] == args.sector]
        total = len(rows)
        unknown = [r["series"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), "No readable C5 observations for selection")
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown))
        meta.update(sector=args.sector, latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if unknown and selected < "1999-06":
            meta["notice"] += (" Coverage starts in December 1990 for combined and agriculture totals, "
                               "June 1998 for other balances and lender splits, and a year after each "
                               "sector total for annual growth. Earlier blanks are outside coverage.")
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C5 workbook: {exc}", meta)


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
