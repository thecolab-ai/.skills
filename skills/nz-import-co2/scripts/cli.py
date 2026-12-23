#!/usr/bin/env python3
"""Read Fuelsaver reference CO₂ values by worksheet, make, model and manufacture year."""
import argparse
from collections import Counter
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "NZ Transport Agency Waka Kotahi"
HOST = "importer.fuelsaver.govt.nz"
BASE = "https://" + HOST
PAGE = BASE + "/resources/templates/pages/calculator/v-1/body.html"
SHEETS = {"nz-new": "NZ New", "japan": "Japan", "other": "Other"}
HEADERS = {"B": "Make", "C": "Model", "D": "Year", "G": "Class", "H": "Tare", "I": "Engine type",
           "J": "CC rating", "L": "Test cycle", "M": "CO₂ 3PWLTP"}
KEYS = ("make", "model", "year", "vehicle_class", "tare_kg", "engine_type_code", "engine_cc",
        "test_cycle", "co2_3pwltp_g_per_km")
NOTICE = ("Reference rows grouped by displayed fields only. Other variants may differ. "
          "Year is manufacture year. No individual vehicle rating, charge or eligibility determination.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reference(page, today):
    path, = re.findall(r'href="(/resources/pdf/Reference-File-of-Vehicles-[0-9]{8}\.xlsx)"', page)
    stamp = datetime.strptime(path[-13:-5], "%Y%m%d").date()
    require(0 <= (today - stamp).days <= 180, "Reference filename date stale or in the future")
    return BASE + path, stamp.isoformat()


def worksheet(book, title):
    info = ET.fromstring(book.read("xl/workbook.xml"))
    sheet, = [e for e in info.findall("{*}sheets/{*}sheet") if e.get("name") == title]
    relation = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
    links = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
    path, = [e.attrib["Target"] for e in links if e.get("Id") == relation]
    require(re.fullmatch(r"worksheets/sheet[0-9]+\.xml", path), "Unexpected sheet relationship")
    return "xl/" + path


def cell_value(cell, strings):
    raw = cell.findtext("{*}v")
    require(raw and cell.find("{*}f") is None, "Missing or computed reference value")
    kind = cell.get("t", "n")
    if kind == "s":
        require(raw.isdecimal() and int(raw) < len(strings), "Invalid string reference")
        return strings[int(raw)].strip()
    require(kind == "n", "Unknown reference cell type")
    return raw.strip()


def values(row, number, strings):
    fields = {}
    for c in row.findall("{*}c"):
        col = c.attrib["r"].rstrip("0123456789")
        if col not in HEADERS:
            continue
        require(c.attrib["r"] == f"{col}{number}" and col not in fields, "Duplicate or misplaced cell")
        fields[col] = cell_value(c, strings)
    if number == 1:
        require(fields == HEADERS, "Workbook columns changed")
        return
    require(all(fields.get(col) for col in HEADERS), "Missing vehicle data")
    for col in "DHIJM":
        require(fields[col].isdecimal(), "Unexpected numeric value")
        fields[col] = int(fields[col])
    require(1900 <= fields["D"] <= 2100 and fields["H"] > 0, "Invalid manufacture year or tare")
    return tuple(fields[col] for col in HEADERS)


def scan(stream, strings, args):
    matches = Counter()
    count = 0
    bounds = filters = None
    for _, node in ET.iterparse(stream):
        if node.tag.endswith("}dimension"):
            bounds = node.attrib["ref"]
        elif node.tag.endswith("}autoFilter"):
            filters = node.attrib["ref"]
        elif node.tag.endswith("}row"):
            count += 1
            require(node.get("r") == str(count), "Missing or repeated workbook row")
            row = values(node, count, strings)
            if (row and row[0].casefold() == args.make and row[1].casefold() == args.model
                    and row[2] == args.year):
                matches[row] += 1
            node.clear()
    require(count > 1 and bounds == filters == f"A1:W{count}", "Incomplete or changed worksheet extent")
    groups = [dict(zip(KEYS, row), records=n) for row, n in matches.items()]
    return groups, count - 1


def parse(body, args):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        require(len(book.namelist()) == len(set(book.namelist())) and
                sum(f.file_size for f in book.infolist()) < 72_000_000, "Unexpected workbook size or duplicates")
        path = worksheet(book, SHEETS[args.sheet])
        table = ET.fromstring(book.read("xl/sharedStrings.xml"))
        strings = ["".join(si.itertext()) for si in table.findall("{*}si")]
        require(len(strings) == int(table.attrib["uniqueCount"]), "Incomplete shared strings")
        with book.open(path) as stream:
            return scan(stream, strings, args)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sheet", choices=SHEETS)
    parser.add_argument("make")
    parser.add_argument("model")
    parser.add_argument("year", type=int, help="year of manufacture")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        args.make, args.model = args.make.strip().casefold(), args.model.strip().casefold()
        today = nztime.now().date()
        if not (args.make and args.model and 1900 <= args.year <= today.year + 1):
            raise InputError("Supply a make, model and valid manufacture year")
        page = nzfetch.fetch_text(PAGE, allowed_hosts={HOST}, timeout=12, max_bytes=200_000)
        url, stamp = reference(page, today)
        data, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=10_000_000)
        groups, total = parse(data, args)
        if not groups:
            raise InputError("No matching rows in this sheet. CO₂ unknown. Check the exact make, model and year.")
        meta = provenance(url, OWNER, latest_data=stamp, licence="All rights reserved")
        meta.update(sheet=SHEETS[args.sheet], total=total, matched=sum(r["records"] for r in groups),
                    returned=len(groups), paging_complete=True, notice=NOTICE, reference_page=PAGE,
                    date_basis="Filename date, Pacific/Auckland", units="CO₂ 3PWLTP g/km, tare kg, engine cc")
        return result_envelope(groups, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, OSError, EOFError, RuntimeError,
            zipfile.BadZipFile, zlib.error, NotImplementedError, LookupError):
        return error_envelope(6, "Cannot verify workbook date, structure or complete vehicle data",
                              provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"© {OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print("{sheet} | file dated {latest_data} NZ | {matched}/{total} rows | {returned} groups".format(**meta))
        print(NOTICE)
        for row in data["results"]:
            print("{make} {model} {year} | {vehicle_class} {tare_kg} kg tare | engine code {engine_type_code} "
                  "{engine_cc} cc | {test_cycle} | CO₂ 3PWLTP {co2_3pwltp_g_per_km} g/km | {records} rows".format(**row))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
