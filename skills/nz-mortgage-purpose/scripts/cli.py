#!/usr/bin/env python3
"""Canonical Python CLI for nz-mortgage-purpose."""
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

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-purpose"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


WORKBOOK = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c33/hc33.xlsx"
HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-mortgage-purpose"}
NOTICE = ("C33 registered bank commitments. One loan can have several purposes. "
          "Use published totals. Amounts rounded independently. Subject to revision.")
PURPOSES = {
    "total": ("All purposes", "ZA"),
    "top-ups": ("Top ups", "ZB"),
    "purchases": ("Property purchases", "ZC"),
    "refinancing": ("Changes in loan provider", "ZD"),
    "other": ("Other", "ZE"),
}
BANDS = [
    ("Total", "A"), ("Higher than 80% LVR", "B"), ("Less than or equal to 80% LVR", "C"),
]
VALUE_COLS = "BCDEFGHIJKLMNOP"
COUNT_COLS = "Q R S T U V W X Y Z AA AB AC AD AE".split()


def plain(text):
    """Text for comparing only. Case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def month_arg(text):
    return re.sub(r"[\u2010-\u2015\u2212]", "-", text.strip())


def purpose_arg(text):
    name = plain(text)
    for purpose, (label, _) in PURPOSES.items():
        if name == plain(label):
            return purpose
    if name == "change of lender":
        return "refinancing"
    if name == "other commitments":
        return "other"
    return name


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
    require(info["B2"].endswith(" - C33") and info["B1"] == PUBLISHER
            and info["A4"] == "Published Date" and data["A4"] == "Unit"
            and data["A5"] == "Series Id", "Unexpected C33 workbook")
    published = excel_date(info["B4"])
    require(published <= today, f"Future C33 release {published}")
    first = date(2017, 1, 31)
    indexes = sorted(int(k[1:]) for k in data if re.fullmatch("A[0-9]+", k) and int(k[1:]) >= 6)
    require(indexes and indexes == list(range(6, 6 + len(indexes))), "Incomplete C33 month sequence")
    latest = excel_date(data[f"A{indexes[-1]}"])
    require(18 <= (published - latest).days <= 40, "Unexpected lag or missing latest C33 month")
    selected = month or latest.isoformat()[:7]
    index = None
    day = latest
    for i in reversed(indexes):
        require(excel_date(data[f"A{i}"]) == day and (day + timedelta(days=1)).day == 1,
                "Unexpected C33 month end")
        if day.isoformat()[:7] == selected:
            index = str(i)
        day = day.replace(day=1) - timedelta(days=1)
    require(excel_date(data["A6"]) == first, "Changed C33 start month")
    if not index:
        raise InputError(f"Month unavailable for C33. Range {first:%Y-%m} to {latest:%Y-%m}")
    columns = {"A", *VALUE_COLS, *COUNT_COLS}
    require({k[:-1] for k in data if re.fullmatch("[A-Z]+5", k)} == columns, "Changed C33 series")
    results = []
    for pos, (value_col, count_col) in enumerate(zip(VALUE_COLS, COUNT_COLS)):
        purpose = list(PURPOSES)[pos % len(PURPOSES)]
        label, suffix = PURPOSES[purpose]
        band, prefix = BANDS[pos // len(PURPOSES)]
        numbers = []
        for n, col, kind, unit in [(1, value_col, "lending", "NZDm"), (2, count_col, "borrowers", "no")]:
            # The two LVR count totals use BA and CA, without the Z in other IDs.
            code = "A" if n == 2 and purpose == "total" and prefix != "A" else suffix
            series = f"LVRN.MMB{n}.{prefix}{code}"
            section = prefix if n == 1 else {"A": "D", "B": "E", "C": "F"}[prefix]
            heading = f"{section}{pos % len(PURPOSES) + 1}. {label}"
            if purpose == "total":
                heading += f" ({section}2+{section}3+{section}4+{section}5)"
            require(data[col + "1"] == f"{band} {kind}" and data[col + "2"] == heading
                    and data[col + "5"] == series and data[col + "4"] == unit,
                    f"Changed C33 column {col}")
            raw = data.get(col + index, "")
            numbers.append(int(raw) if re.fullmatch("[0-9]{1,12}", raw) else None)
        results.append(dict(purpose=purpose, purpose_label=label, lvr=band,
                            nzd_million=numbers[0], committed_loans=numbers[1],
                            nzd_million_series=data[value_col + "5"], committed_loans_series=data[count_col + "5"]))
    return published.isoformat(), latest.isoformat()[:7], selected, results


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--month", type=month_arg, help="YYYY-MM, default latest in selected series")
    parser.add_argument("--purpose", type=purpose_arg, choices=PURPOSES, help="Refinancing means a change of lender. Omit for all groups")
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
        total = len(rows)
        if args.purpose:
            rows = [r for r in rows if r["purpose"] == args.purpose]
        meta.update(latest_data=published, workbook_url=url, latest_month=latest, month=selected,
                    total=total, returned=len(rows), paging_complete=True,
                    timezone="Pacific/Auckland", notice=NOTICE)
        if (today - date.fromisoformat(published)).days > 45:
            meta["notice"] += " Possibly stale. This release is over 45 days old. Check for an update."
        fields = ("nzd_million", "committed_loans")
        missing = {r[k + "_series"]: f"{r['purpose_label']} {r['lvr']} {k}"
                   for r in rows for k in fields if r[k] is None}
        require(len(missing) < len(rows) * len(fields), "No verifiable observations for selection")
        meta.update(partial=bool(missing), missing_count=len(missing), missing_series=list(missing))
        if missing:
            meta["notice"] += f" Partial result. Unknown observations ({len(missing)}): " + ", ".join(missing.values())
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError, TypeError, BadZipFile, ET.ParseError, RuntimeError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify C33 workbook: {exc}", meta)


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
        print(meta["month"], meta["returned"], "of", meta["total"], "rows")
        print(meta["notice"])
        for row in data["results"]:
            amount = "unknown" if row["nzd_million"] is None else f"NZD {row['nzd_million']:,} million"
            count = "unknown" if row["committed_loans"] is None else f"{row['committed_loans']:,}"
            print(f"{row['purpose_label']} | {row['lvr']} | {amount} | {count} loans")
        print(meta["workbook_url"])
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
