#!/usr/bin/env python3
"""Read NSW council rate pegs from IPART's final results workbooks."""
import html
import unicodedata
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Independent Pricing and Regulatory Tribunal"
HOST = "www.ipart.nsw.gov.au"
URL = "https://www.ipart.nsw.gov.au/Home/Industries/Local-Government/For-Ratepayers/The-rate-peg"
FILE = f"https://{HOST}/sites/default/files/cm9_documents/Final-rate-pegs-and-components-for-all-councils-"
# Title row, column headings row, first council row, percentage columns, publication year.
LAYOUT = {"2026-27": (6, 8, 9, "ILM", 2025), "2027-28": (7, 9, 11, "HKL", 2026)}
NOTICE = ("Financial year from July to June, NSW local dates. The rate peg concerns council general "
          "income overall. Individual rates may change differently. Special variations, catch-up amounts "
          "and service charges are outside this table.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--year", choices=LAYOUT, required=True, help="financial year")
    p.add_argument("--council", help="part of published council name")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.council is not None and not plain(args.council):
        p.error("empty council name")
    return args


def xml(archive, name):
    body = archive.read("xl/" + name + ".xml")
    if any(token in body for token in (b"<!DOCTYPE", b"<!ENTITY", b"\x00")):
        raise ValueError("unexpected XML")
    return ET.fromstring(body)


def percent(value):
    # The published values are multiples of 0.1%, stored as binary fractions.
    number = float(value) * 100
    if not 0 <= number <= 100 or abs(round(number, 1) - number) > 1e-10:
        raise ValueError("unexpected rate peg units or precision")
    return round(number, 1)


def workbook(raw, year):
    title, header, first, columns, _ = LAYOUT[year]
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(f.file_size for f in archive.infolist()) > 3000000:
            raise ValueError("oversized workbook")
        if len(xml(archive, "workbook").findall(".//{*}sheet")) != 1:
            raise ValueError("unexpected sheet count")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip()
                   for s in xml(archive, "sharedStrings")]
        sheet = xml(archive, "worksheets/sheet1")
    extent = sheet.find("{*}dimension").attrib["ref"]
    if not re.fullmatch("B2:" + columns[-1] + "[0-9]+", extent):
        raise ValueError("changed table bounds")
    # Both files end with a spacer row included in the sheet dimensions.
    stop = int(extent.split(":")[1][1:])
    rows = {}
    for row in sheet.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows or index > stop:
            raise ValueError("duplicate or unexpected row")
        values = rows[index] = {}
        for cell in row.findall("{*}c"):
            ref = cell.attrib["r"]
            col = ref.rstrip("0123456789")
            if col not in tuple("B" + columns):
                continue
            if ref != col + str(index) or col in values or cell.find("{*}f") is not None:
                raise ValueError("unexpected cell reference or formula")
            value = cell.findtext("{*}v")
            if value is None:
                continue
            kind = cell.get("t", "n")
            if kind == "s" and value.isdecimal() and (index < first or col == "B"):
                value = strings[int(value)]
            elif kind != "n" or col == "B":
                raise ValueError("changed cell format")
            values[col] = value
    expected = ["Council", "Core Rate Peg", "Population factor", "Final Rate Peg"]
    if (rows[title]["B"] != "Final rate pegs and components for all councils, " + year
            or [rows[header][k] for k in "B" + columns] != expected or rows[stop] or first >= stop):
        raise ValueError("changed financial year, columns or final row")
    results = []
    for index in range(first, stop):
        row = rows[index]
        core, population, final = (percent(row[c]) for c in columns)
        if not row["B"] or abs(core + population - final) > 1e-9:
            raise ValueError("missing council or inconsistent published components")
        results.append(dict(council=row["B"], core_peg_percent=core,
                            population_factor_percent=population, final_peg_percent=final))
    if len({r["council"].casefold() for r in results}) != len(results):
        raise ValueError("duplicate council")
    return results


def lookup(args):
    source = FILE + args.year + ".XLSX"
    data, _, final = nzfetch.fetch_bytes(source, allowed_hosts=[HOST], timeout=15, max_bytes=500000, same_page=True)
    if final != source:
        raise ValueError("unexpected workbook redirect")
    rows = workbook(data, args.year)
    term = plain(args.council)
    matches = [r for r in rows if term in plain(r["council"])]
    if not matches:
        raise InvalidInput("unknown council, omit --council for published names")
    meta = provenance(source, OWNER, licence="CC BY 3.0 Australia with exceptions", latest_data=args.year)
    meta.update(financial_year=args.year, total_count=len(matches), council_count=len(rows), paging_finished=True,
                warning=NOTICE, attribution=f"© {OWNER} ({LAYOUT[args.year][-1]}). "
                f"For current information go to https://{HOST}/Home")
    return matches, meta


def display(rows, meta):
    print(meta["attribution"])
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(f"{meta['financial_year']} | all {len(rows)} matches in {meta['council_count']} councils")
    print(NOTICE)
    for row in rows:
        print("{council} | final {final_peg_percent:.1f}% | core {core_peg_percent:.1f}% | "
              "population factor {population_factor_percent:.1f}%".format(**row))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, LookupError, AttributeError, OverflowError,
            zipfile.BadZipFile, ET.ParseError, RuntimeError, OSError, zlib.error, EOFError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid rate peg workbook: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
