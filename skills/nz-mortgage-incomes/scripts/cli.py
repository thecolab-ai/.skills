#!/usr/bin/env python3
"""Canonical Python CLI for nz-mortgage-incomes."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-borrower-gross-income-bgi"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c41/hc41.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-mortgage-incomes"}
NOTICE = ("C41. Borrower gross income (BGI) counts income accepted by banks for servicing. "
          "TDTI is total debt to income. New commitments include increases. Amounts in NZD millions, "
          "averages in NZD thousands. Groups overlap and boundary rules differ. Figures may be revised.")
GROUPS = ("first-home", "other-owner", "combined")
DTI = (("B", "TDTI <= 3"), ("C", "3 < TDTI <= 4"), ("D", "4 < TDTI <= 5"),
       ("E", "5 < TDTI <= 6"), ("W1", "TDTI > 6"))
INCOME = (("W1", "BGI <= $65,000"), ("D", "$65,000 < BGI <= $90,000"),
          ("E", "$90,000 < BGI <= $115,000"), ("F", "$115,000 < BGI <= $140,000"),
          ("G", "$140,000 < BGI <= $165,000"), ("H", "$165,000 < BGI <= $190,000"),
          ("J", "$190,000 < BGI <= $215,000"), ("K", "$215,000 < BGI <= $240,000"),
          ("L", "BGI > $240,000"))
JOINT = (("W2N", "BGI < $90,000"), ("W3N", "$90,000 <= BGI < $140,000"),
         ("W4N", "$140,000 <= BGI < $190,000"), ("W5N", "$190,000 <= BGI < $240,000"),
         ("LN", "BGI >= $240,000"))


def series_headers():
    # Series IDs and labels are paired so a changed income cutoff cannot reuse an old label.
    series = {}
    for borrower, code, name, letters in (
        ("first-home", "B", "first home buyer", "ABE"),
        ("other-owner", "C", "other owner occupier without investment property collateral", "CDF"),
    ):
        plural = name.replace("buyer", "buyers").replace("occupier", "occupiers").replace(" property", "")
        for i, (band, label) in enumerate(DTI, 1):
            series["DTINI.MPI." + band + code] = (
                borrower, "Gross income for " + name, f"{letters[0]}{i}. {label}", "NZDm")
            series["DTINI.MPA." + band + code] = (
                borrower, "Average gross income for " + plural, f"{letters[1]}{i}. {label}", "NZD000s")
        for i, (band, label) in enumerate(INCOME, 1):
            series["DTINB.MPV." + band + code] = (
                borrower, "New commitments to " + name, f"{letters[2]}{i}. {label}", "NZDm")
    group = "New commitments to borrower without investment property collateral"
    for j, (prefix, income) in enumerate(JOINT):
        for i, (band, label) in enumerate(DTI, 1):
            series["DTINB.MPV." + prefix + band] = (
                "combined", group, f"G{j * len(DTI) + i}. {income}, {label}", "NZDm")
    return series


SERIES = series_headers()


def plain(text):
    """Text for comparing only. Case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def month_arg(text):
    return re.sub(r"[\u2010-\u2015\u2212]", "-", text.strip())


def borrower_arg(text):
    name = plain(text)
    if name in ("fhb", "first home buyer", "first home buyers"):
        return "first-home"
    if name in ("borrower without investment property collateral",
                "borrowers without investment property collateral"):
        return "combined"
    if re.fullmatch(r"other owner occupiers?( without investment( property)? collateral)?", name):
        return "other-owner"
    return name.replace(" ", "-")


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
                require(ref not in data, "Duplicate cell")
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                kind = cell.get("t", "n")
                if kind != "n":
                    # An integer stored as text is still usable. Keep malformed
                    # references local to observations and reject them elsewhere.
                    try:
                        require(kind == "s" and re.fullmatch("[0-9]+", value), "Bad shared string")
                        value = strings[int(value)]
                    except (ValueError, IndexError, OverflowError):
                        require(name == "Data" and re.fullmatch(
                            r"(?:[B-Z]|[A-Z]{2})(?:[6-9]|[1-9]\d+)", ref), "Invalid Excel cell " + ref)
                        value = ""
                data[ref] = value
            return data
        return cells("Data"), cells("Table Description")


def excel_date(value):
    require(value.isdigit() and 0 < int(value) < 100000, "Invalid Excel date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def parse(blob, month, today):
    data, info = read_book(blob)
    require(info["B2"] == "Debt to income (DTI) - gross income purpose use - C41"
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected C41 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C41 release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C41 month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest C41 month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C41 month end")
        months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(day == date(2017, 5, 31) and months, "Changed C41 start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for C41. Range {min(months)} to {latest}")
    columns = {key[:-1]: value for key, value in data.items() if re.fullmatch("[A-Z]+5", key) and key != "A5"}
    require(len(columns) == len(SERIES) and set(columns.values()) == SERIES.keys(), "Changed C41 series")
    results = []
    for col, series in columns.items():
        borrower, group, label, unit = SERIES[series]
        require(data[col + "1"] == group and data[col + "2"] == label
                and data[col + "4"] == unit, f"Check C41 column {col}")
        raw = data.get(col + months[selected], "")
        value = int(raw) if re.fullmatch("[0-9]{1,12}", raw) else None
        results.append(dict(borrower=borrower, group=group, label=label, series=series,
                            value=value, unit="NZD thousand" if unit == "NZD000s" else "NZD million"))
    return published.isoformat(), latest, selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", type=month_arg, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--borrower", type=borrower_arg, choices=GROUPS)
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
        published, latest, selected, rows = parse(body, args.month, today)
        rows = [r for r in rows if not args.borrower or r["borrower"] == args.borrower]
        total = len(rows)
        unknown = [r["series"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), "No readable C41 observations for selection")
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown))
        meta.update(borrower=args.borrower, latest_data=published, workbook_url=url, latest_month=latest, month=selected,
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
        return error_envelope(6, f"Cannot verify C41 workbook: {exc}", meta)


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
