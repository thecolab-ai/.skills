#!/usr/bin/env python3
"""Canonical Python CLI for nz-mortgage-repricing."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-fully-secured-by-residential-mortgage"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s33/hs33.xlsx"
LONG_RUN = WORKBOOK.removesuffix(".xlsx") + "-long-run.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-mortgage-repricing"}
NOTICE = ("S33 month-end balances in NZD millions. Fixed bands show full outstanding principal "
          "by next rate reset. Floating includes offset loans. Totals overlap components and "
          "rounding can affect sums. Series breaks and revisions may affect comparisons.")
GROUPS = {
    "total": ("Loans fully secured by residential mortgage", "B C D", 1, 1),
    "owner-occupiers": ("Owner occupier property use", "E F G H I J K L M N O", 2, 5),
    "investors": ("Residential investor property use", "P Q R S T U V W X Y Z", 3, 6),
    "business": ("Business loans secured by residential property", "AA AB AC AD AE AF AG AH AI AJ AK", 4, 7),
}
FIELDS = [
    ("A", "Total"), ("FB", "Floating"), ("MY", "Fixed"),
    ("M3", "=>1 day and <=3 months"), ("M6", ">3 months and <=6 months"),
    ("Y1", ">6 months and <=1 year"), ("Y2", ">1 year and <=2 years"),
    ("Y3", ">2 years and <=3 years"), ("Y4", ">3 years and <=4 years"),
    ("Y5", ">4 years and <=5 years"), ("Y6", ">5 years"),
]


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


def parse(blob, month, today, long_run=False):
    data, info = read_book(blob)
    title = ("Banks: Assets - Floating and fixed loans fully secured by residential mortgage - S33" if long_run
             else "Banks: Assets - Loans fully secured by residential mortgage by repricing - S33")
    require(info["B2"] == title
            and info["B1"] == PUBLISHER
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", "Unexpected S33 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future S33 release {published}")
    first = date(2004 if long_run else 2016, 12, 31)
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete S33 month sequence")
    latest = excel_date(data[f"A{indexes[-1]}"])
    require(20 <= (published - latest).days <= 35, "Unexpected lag or missing latest S33 month")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected S33 month end")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(excel_date(data["A6"]) == first, "Changed S33 start month")
    if not index:
        raise InputError(f"Month unavailable for S33. Range {first:%Y-%m} to {latest:%Y-%m}")
    groups = {"total": GROUPS["total"]} if long_run else GROUPS
    columns = {c for _, cols, _, _ in groups.values() for c in cols.split()}
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == columns | {"A"}, "Changed S33 series")
    results = []
    for key, (title, cols, total, detail) in groups.items():
        for pos, col in enumerate(cols.split()):
            suffix, label = FIELDS[pos]
            series = f"BSRA.MAM{detail if pos else total}A4.{suffix}"
            heading = data[col + "2"]
            if not long_run:
                heading = heading.split(" (")[0].partition(" ")[2]
            require(data[col + "1"] == title and heading.replace(" ", "") == label.replace(" ", "")
                    and data[col + "4"] == "NZDm" and data[col + "5"] == series,
                    f"Changed S33 column {col}")
            raw = data.get(col + index, "")
            value = int(raw) if re.fullmatch("[0-9]{1,10}", raw) else None
            results.append(dict(group=key, property_use=title, series=series,
                                rate_type=label if pos < 3 else "Fixed",
                                time_to_repricing=label if pos >= 3 else None,
                                balance_nzd_million=value))
    return published.isoformat(), latest.isoformat()[:7], selected, results


def group_name(text):
    names = {plain(key): key for key in GROUPS}
    names.update({plain(title): key for key, (title, *_) in GROUPS.items()})
    names.update({"owner occupier": "owner-occupiers", "investor": "investors",
                  "residential investor": "investors"})
    return names.get(plain(text).removesuffix(" ($m)"), text)


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest in selected series")
    parser.add_argument("--group", type=group_name, choices=GROUPS, help="Limit to one S33 group or property use")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        long_run = args.month is not None and args.month < "2016-12"
        if long_run and args.group not in (None, "total"):
            raise InputError("Property use and repricing bands begin in 2016-12. Only totals are available from 2004-12.")
        if long_run and args.month < "2004-12":
            raise InputError("S33 totals begin in 2004-12")
        url = LONG_RUN if long_run else WORKBOOK
        body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=500_000, headers=HEADERS,
                                             browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        if final not in (url, url + "?download=1"):
            raise ValueError("Unexpected workbook redirect")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, latest, selected, rows = parse(body, args.month, today, long_run)
        total = len(rows)
        rows = [r for r in rows if not args.group or r["group"] == args.group]
        unknown = [r["series"] for r in rows if r["balance_nzd_million"] is None]
        require(len(unknown) < len(rows), "No readable S33 observations for selection")
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown))
        meta.update(latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if long_run:
            meta["notice"] += (" Long-run estimates from the earlier survey. Only totals are available "
                               "before December 2016, without property use or repricing bands.")
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify S33 workbook: {exc}", meta)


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
            print("Partial results. Unknown balances", meta["missing_count"], *meta["missing_series"])
        print("Group | Rate | Time until repricing | NZD million")
        for r in data["results"]:
            value = r["balance_nzd_million"]
            print(r["property_use"], r["rate_type"], r["time_to_repricing"] or "—",
                  "unknown" if value is None else value, sep=" | ")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
