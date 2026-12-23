#!/usr/bin/env python3
"""Read aggregate dog registrations from the Ministry's annual NDD snapshots."""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

SOURCE_URL = "https://www.mcert.govt.nz/our-work/local-government/dog-control/dog-control-statistics/"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport"
LICENCE = "CC BY 3.0 NZ"
HOSTS = {"www.mcert.govt.nz"}
NATIONAL = "New Zealand"
TOTAL = "all pure and cross breeds"
CATEGORIES = ("A_Registered dogs (total)", "B_Registered pure breed", "C_Registered cross breed")
ITEMS = {
    "1001_total": "registered",
    "1002_female": "female",
    "1003_male": "male",
    "1004_de-sexed": "desexed",
    "1005_micro-chipped": "microchipped",
    "1006_classified as menacing": "menacing",
    "1007_classified as dangerous": "dangerous",
}
HEADER = ["Council name", "Dog control statistics category", "Subcategory",
          "Item", "FY ending 30 June", "Value"]
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
COUNCILS = 67
GROUPS = 38


class InputError(ValueError):
    """Unknown selection or invalid arguments."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def workbook_url(html):
    links = re.findall(r'href="([^"]+\.xlsx)"', html, re.I)
    if len(links) != 1 or not links[0].startswith("/assets/") or "dog-control" not in links[0].lower():
        raise ValueError("Expected one dog-control workbook on the release page")
    return urljoin(SOURCE_URL, links[0])


def sheet_rows(book):
    """Stream the raw sheet, checking column order, cell types and row continuity."""
    strings = ["".join(si.itertext()) for si in ET.fromstring(book.read("xl/sharedStrings.xml"))]
    if not any("31 May before 2025; 30 June from 2025 onwards" in s for s in strings):
        raise ValueError("NDD snapshot date convention changed")
    last = number = 0
    with book.open("xl/worksheets/sheet2.xml") as sheet:
        for _, row in ET.iterparse(sheet):
            if row.tag == NS + "dimension":
                dimension = re.fullmatch(r"A1:F(\d+)", row.get("ref", ""))
                if not dimension:
                    raise ValueError("Unexpected raw sheet dimensions")
                last = int(dimension[1])
            if row.tag != NS + "row":
                continue
            number += 1
            if row.get("r") != str(number) or len(row) != 6:
                raise ValueError(f"Missing or changed row {number}")
            values = []
            for col, cell in zip("ABCDEF", row):
                if cell.get("r") != f"{col}{number}":
                    raise ValueError(f"Unexpected column at {col}{number}")
                value = cell.findtext(NS + "v", "")
                if cell.get("t") == "s" and value.isdecimal():
                    value = strings[int(value)]
                elif cell.get("t", "n") != "n":
                    raise ValueError(f"Unexpected type at {col}{number}")
                values.append(value)
            row.clear()
            if number == 1:
                if values != HEADER:
                    raise ValueError("Raw data headings changed")
            else:
                yield values
    if number != last or number < 2:
        raise ValueError("Incomplete raw sheet")


def snapshot(year):
    return date(year, 5, 31) if year < 2025 else date(year, 6, 30)


def parse(body, requested, today):
    current = requested
    selected = {}
    years = set()
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        for member, limit in [("xl/sharedStrings.xml", 1_000_000), ("xl/worksheets/sheet2.xml", 150_000_000)]:
            if book.getinfo(member).file_size > limit:
                raise ValueError("Unexpected workbook size")
        for area, category, group, item, year, value in sheet_rows(book):
            if category.startswith(("D_", "E ", "F ")) or area == "NZ excluding Auckland":
                continue
            if category not in CATEGORIES or item not in ITEMS or not area or not group:
                raise ValueError("Unknown registration category, area or measure")
            year = int(year)
            years.add(year)
            if requested is None and (current is None or year > current):
                selected.clear()
                current = year
            if year != current:
                continue
            key = area, group
            record = selected.setdefault(key, {"council": area, "group": group, "category": category})
            if ITEMS[item] in record or category != record["category"] or not value.isdecimal():
                raise ValueError(f"Duplicate or invalid count for {area}, {group}, {item}")
            record[ITEMS[item]] = int(value)
    if not years or snapshot(max(years)) > today or (today - snapshot(max(years))).days > 450:
        raise ValueError("NDD snapshot is absent, future-dated or stale")
    if requested is not None and requested not in years:
        raise InputError(f"Available snapshot years: {sorted(years)}")
    year = max(years) if requested is None else requested
    areas = {a for a, _ in selected}
    groups = {g for _, g in selected}
    if NATIONAL not in areas or len(areas) != COUNCILS + 1 or TOTAL not in groups or len(groups) != GROUPS:
        raise ValueError("Council or breed coverage changed")
    # Earlier national rows omit four named breeds that councils still reported.
    for area in areas:
        for group in groups:
            row = selected.get((area, group))
            if row is None and area == NATIONAL and year < 2017 and group in {
                "Brazilian Fila", "Dogo Argentino", "Perro de Presa Canario", "Tosa, Japanese"
            }:
                continue
            if row is None or not all(field in row for field in ITEMS.values()):
                raise ValueError(f"Incomplete registration counts for {area}, {group}")
    return selected, year, max(years)


def normalise(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if c.isalnum())


def match(name, choices, kind):
    key = normalise(name)
    matches = [label for label in choices if key and normalise(label) == key]
    if not matches:
        matches = [label for label in choices if key and key in normalise(label)]
    if len(matches) != 1:
        raise InputError(f"Unknown or ambiguous {kind}. Choose from {sorted(matches or choices)}")
    return matches[0]


def lookup(args):
    page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts=HOSTS, max_bytes=1_000_000, timeout=12)
    url = workbook_url(page)
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, max_bytes=25_000_000, timeout=30)
    data, year, latest = parse(body, args.year, datetime.now(NZ).date())
    areas = {a for a, _ in data}
    council = match(args.council, areas, "council") if args.council is not None else None
    if args.command == "counts":
        group = match(args.breed, {g for _, g in data}, "breed") if args.breed is not None else TOTAL
    else:
        group = None
    rows = [r for (a, g), r in sorted(data.items())
            if (council is None or a == council) and (group is None or group == g)]
    if not rows:
        raise InputError("Group not published for that area and year")
    meta = provenance(final, PUBLISHER, licence=LICENCE, latest_data=snapshot(latest).isoformat())
    warnings = ["Council uploads may be incomplete. Figures are unadjusted. National and breed totals overlap other rows."]
    zero = sorted(a for a in areas if data[a, TOTAL]["registered"] == 0)
    if zero and (council in (None, NATIONAL) or council in zero):
        warnings.append("Zero total reported, coverage unknown: " + ", ".join(zero))
    if year < 2017 and council in (None, NATIONAL):
        warnings.append("Some breed rows are absent from national figures. Missing means unknown.")
    meta.update(snapshot_nz=snapshot(year).isoformat(), unit="dogs", total_rows=len(rows),
                paging_complete=True, warnings=warnings)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    counts = sub.add_parser("counts", help="one breed group or total, all areas by default")
    counts.add_argument("--breed", help="published group or unique part, e.g. Labrador")
    breeds = sub.add_parser("breeds", help="all published groups for one council or New Zealand")
    for command in (counts, breeds):
        command.add_argument("--council", required=command is breeds, help="area or unique part of its name")
        command.add_argument("--year", type=int, help="snapshot year, default latest")
        command.add_argument("--json", action="store_true")
    try:
        result = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, IndexError, TypeError, ET.ParseError, OSError, EOFError,
            zipfile.BadZipFile, zlib.error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        message = str(exc)
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        meta = result["meta"]
        print(f"{meta['snapshot_nz']} NZ | rows returned: {meta['total_rows']} (complete) | dogs")
        for row in result["results"]:
            print(row["council"], row["group"], *(f"{k}={row[k]}" for k in ITEMS.values()), sep=" | ")
        print(*meta["warnings"], sep="\n")
        print(PUBLISHER, LICENCE, meta["source_url"], meta["retrieved_at"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
