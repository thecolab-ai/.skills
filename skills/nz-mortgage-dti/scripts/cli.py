#!/usr/bin/env python3
"""Canonical Python CLI for nz-mortgage-dti."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-lending-by-debt-to-income-dti-purpose-use"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c40/hc40.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-mortgage-dti"}
NOTICE = ("C40 monthly mortgage commitments. Borrower numbers count committed loans. TDTI is total debt "
          "relative to gross income. Unknown is a published DTI category. A null value means no verified "
          "observation. LVR above 80% is a subset. Auckland is based on collateral. "
          "Totals and subsets overlap. Figures may be rounded or revised.")
BORROWERS = {"T": "total", "B": "first-home", "C": "other-owner", "D": "owner-with-investment", "E": "investors"}
# Group letter, borrower code, Auckland subset and source heading.
GROUPS = {
    "A": ("T", False, "Total new commitments"),
    "B": ("B", False, "New commitments to first home buyers"),
    "C": ("B", True, "New commitments to Auckland first home buyers"),
    "D": ("C", False, "New commitments to other owner-occupiers without investment property collateral"),
    "E": ("C", True, "New commitments to Auckland other owner-occupiers without investment property collateral"),
    "F": ("D", False, "New commitments to other owner-occupiers with investment property collateral ($m)"),
    "G": ("D", True, "New commitments to Auckland other owner-occupiers with investment property collateral"),
    "H": ("E", False, "New commitments to investors"),
    "I": ("E", True, "New commitments to Auckland area investors"),
    "J": ("T", False, "Total borrower number"),
    "K": ("B", False, "First home buyers borrower number"),
    "L": ("B", True, "Auckland first home buyers borrower number"),
    "M": ("C", False, "Other owner-occupiers without investment property collateral borrower number"),
    "N": ("C", True, "Auckland other owner-occupiers without investment property collateral borrower number"),
    "O": ("D", False, "Other owner-occupiers with investment property collateral borrower number"),
    "P": ("D", True, "Auckland other owner-occupiers with investment property collateral borrower number"),
    "Q": ("E", False, "Investors borrower numbers"),
    "R": ("E", True, "Auckland investors borrower numbers"),
}
BANDS = {
    "B": "TDTI <= 3", "C": "3 < TDTI <= 4", "D": "4 < TDTI <= 5", "E": "5 < TDTI <= 6",
    "F": "6 < TDTI <= 7", "G": "7 < TDTI <= 8", "H": "8 < TDTI <= 9",
    "W1": "TDTI > 6 (excl. unknown)", "W3": "TDTI > 7 (excl. unknown)",
    "W5": "TDTI > 9 (excl. unknown)", "U": "Unknown",
}


def series_index():
    """Match the workbook's group and band identifiers independently of column order."""
    result = {}
    for letter, (code, auckland, group) in GROUPS.items():
        amount = letter < "J"
        prefix = "DTIN.MPV" if amount else "DTIN.MPN"
        if code == "T":
            bands = [(prefix, "Total"), (prefix + ".U", "TDTI unknown")]
        else:
            ids = ["B", "C", "D", "E", "F"] + (["W3"] if code == "B" else ["G", "H", "W5"])
            suffix = code + ("B" if auckland else "")
            bands = [(f"{prefix}.{key}{suffix}", BANDS[key]) for key in ids + ["U"]]
            if letter in ("B", "D"):
                bands.extend((f"DTINV.MPV.{key}{code}W1", BANDS[key] + ", LVR > 80%")
                             for key in ("B", "C", "D", "E", "W1", "U"))
        for pos, (series, label) in enumerate(bands, 1):
            result[series] = (group, f"{letter}{pos}. {label}", "NZDm" if amount else "no",
                              BORROWERS[code], "auckland" if auckland else "nz")
    return result


SERIES = series_index()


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
    if name == "investor":
        return "investors"
    for owners in ("other owner occupier", "other owner occupiers"):
        if name == owners + " without investment property collateral":
            return "other-owner"
        if name == owners + " with investment property collateral":
            return "owner-with-investment"
    return name.replace(" ", "-")


def area_arg(text):
    name = plain(text)
    return {"tamaki makaurau": "auckland", "new zealand": "nz"}.get(name, name)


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
    require(info["B2"] == "Debt to income - purpose use - C40"
            and info["B1"] == PUBLISHER and info["A4"] == "Published Date"
            and data["A4"] == "Unit" and data["A5"] == "Series Id", "Unexpected C40 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C40 release {published}")
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C40 month sequence")
    last = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - last).days <= 38, "Unexpected lag or missing latest C40 month")
    months = {}
    day = last
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C40 month end")
        months[day.isoformat()[:7]] = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(day == date(2017, 5, 31) and months, "Changed C40 start month")
    latest = max(months)
    selected = month or latest
    if selected not in months:
        raise InputError(f"Month unavailable for C40. Range {min(months)} to {latest}")
    columns = {key[:-1]: value for key, value in data.items() if re.fullmatch("[A-Z]+5", key) and key != "A5"}
    require(len(columns) == len(SERIES) and set(columns.values()) == SERIES.keys(), "Changed C40 series")
    results = []
    for col, series in columns.items():
        group, label, unit, borrower, area = SERIES[series]
        heading = " ".join(data[col + "2"].split())
        require(group == data[col + "1"] and data[col + "4"] == unit and
                heading.replace("(ex. unknown)", "(excl. unknown)").casefold() == label.casefold(),
                f"Check C40 heading, band or unit at {col}")
        raw = data.get(col + months[selected], "")
        value = int(raw) if re.fullmatch("[0-9]{1,10}", raw) else None
        results.append(dict(borrower=borrower, area=area, group=group, label=heading, series=series,
                            value=value, unit="NZD million" if unit == "NZDm" else "committed loans"))
    return published.isoformat(), latest, selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", type=month_arg, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--area", type=area_arg, choices=["nz", "auckland"], default="nz")
    parser.add_argument("--borrower", type=borrower_arg, choices=list(BORROWERS.values()))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use month YYYY-MM")
        if args.area == "auckland" and args.borrower == "total":
            raise InputError("C40 has no Auckland total")
        if args.borrower in ("investors", "owner-with-investment") and args.month and args.month < "2018-10":
            raise InputError("Series for this group begin in 2018-10")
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
        rows = [r for r in rows if r["area"] == args.area and (not args.borrower or r["borrower"] == args.borrower)]
        total = len(rows)
        unknown = [r["series"] for r in rows if r["value"] is None]
        require(len(unknown) < len(rows), "No readable C40 observations for selection")
        meta.update(partial=bool(unknown), missing_series=unknown, missing_count=len(unknown))
        meta.update(area=args.area, borrower=args.borrower, latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if selected < "2018-10" and unknown:
            meta["notice"] += (" Some bands and borrower groups start in October 2018. "
                               "Earlier blanks do not indicate zero lending.")
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C40 workbook: {exc}", meta)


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
        print("Group | TDTI band | Value | Unit")
        for r in data["results"]:
            value = r["value"]
            print(r["group"], r["label"],
                  "unknown" if value is None else value, r["unit"], sep=" | ")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
