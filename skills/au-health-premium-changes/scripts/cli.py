#!/usr/bin/env python3
"""Read the 1997–2026 private health insurance premium changes workbook."""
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
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.health.gov.au"
SLUG = "average-annual-price-changes-in-private-health-insurance-premiums"
URL = f"https://{HOST}/sites/default/files/2026-02/{SLUG}_0.xlsx"
PAGE = f"https://{HOST}/resources/publications/{SLUG}"
OWNER = "Australian Government Department of Health, Disability and Ageing"
TERMS = ("Personal or internal non-commercial use only. Retain copyright and disclaimer notices. "
         "https://www.health.gov.au/using-our-websites/copyright")
NOTE = ("Fixed 1997–2026 edition. Annual averages only. Individual policies may differ. "
        "Names, membership and profit status are edition labels. Current status unknown.")
COLUMNS = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["A" + c for c in "ABCDEFGH"]
YEARS = dict(zip(map(str, range(1997, 2027)), COLUMNS[4:], strict=True))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def normalize_conjunctions(text):
    return re.sub(r"\s*(?:&|\band\b)\s*", " & ", text).strip()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def sheet(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 500_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        xml = read("xl/worksheets/sheet1.xml")
        styles = [style.get("numFmtId") for style in read("xl/styles.xml").find("{*}cellXfs")]

    def read_row(row, index, fields):
        # Read the name first even if a damaged price cell precedes it.
        for cell in sorted(row.findall("{*}c"), key=lambda c: c.get("r") != f"B{index}"):
            match = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not match or match[1] in fields:
                raise ValueError("Unexpected cell reference")
            col = match[1]
            value = cell.findtext("{*}v")
            if value is None:
                if cell.get("t", "n") != "n" or len(cell):
                    raise ValueError("Unexpected blank cell")
                continue
            if len(cell) != 1:
                raise ValueError("Unexpected formula or cell structure")
            if 2 <= index <= 37 and col in COLUMNS[4:]:
                style = cell.get("s", "")
                if not style.isdigit() or styles[int(style)] != "10":
                    raise ValueError("Expected percentage with two decimals")
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())

    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Duplicate worksheet row")
        fields = {}
        try:
            read_row(row, index, fields)
        except (ValueError, KeyError, IndexError):
            if not 2 <= index <= 36:
                raise
            # Keep only a readable label for the skipped-row report.
            fields = {"B": fields.get("B", "")}
        rows[index] = fields
    return rows


def percent(value):
    if value == "-":
        return None
    if not re.fullmatch(r"-?[0-9](?:\.[0-9]{1,20})?(?:E-[0-9]{1,2})?", value):
        raise ValueError("Invalid percentage cell")
    fraction = Decimal(value)
    if abs(fraction) >= 1:
        raise ValueError("Unexpected annual change")
    return format(fraction, ".2%")


def parse(raw, year, skipped=None):
    if skipped is None:
        skipped = []
    rows = sheet(raw)
    headers = ["#", "Active Private health insurer", "Membership", "Profit status", *YEARS]
    if (set(rows) - set(range(1, 41)) or rows[1] != dict(zip(COLUMNS, headers, strict=True))
            or rows[38] or rows[40]["AH"] != "end of report"):
        raise ValueError("Unexpected workbook dimensions or columns")
    industry = rows[37]
    if set(industry) != {"B", *COLUMNS[4:]} or industry["B"] != "Industry Average":
        raise ValueError("Missing industry average")
    col = YEARS[year]
    average = percent(industry[col])
    if not average:
        raise ValueError("Unknown industry average")
    aliases = {}
    for number, stars in [(39, "*"), (40, "**")]:
        prefix = stars + " Trading as "
        text = rows[number]["B"]
        if not text.startswith(prefix) or not text[len(prefix):].strip():
            raise ValueError("Missing trading name")
        aliases[stars] = text[len(prefix):]
    insurers = {i: rows.get(i, {}) for i in range(2, 37)}
    names = Counter(row.get("B") for row in insurers.values())
    markers = Counter(name[len(name.rstrip("*")):] for name in names.elements() if name)
    if set(aliases) - markers.keys() and all(row.get("B") for row in insurers.values()):
        raise ValueError("Missing trading name marker")
    results = []
    for index, row in insurers.items():
        name = row.get("B", "")
        base_name = name.rstrip("*")
        stars = name[len(base_name):]
        try:
            if (set(row) != set(COLUMNS) or row["A"] != str(index - 1)
                    or not base_name or names[name] != 1
                    or row["C"] not in ("Open", "Restricted") or row["D"] not in ("For-profit", "Not-for-profit")
                    or (stars and (stars not in aliases or markers[stars] != 1))):
                raise ValueError("Incomplete or ambiguous insurer row")
            change = percent(row[col])
        except ValueError as exc:
            label = name if base_name else "unidentified insurer"
            skipped.append(f"row {index} ({label}): {exc}")
            continue
        results.append(dict(insurer=name, trading_as=aliases.get(stars), premium_change=change,
                            membership=row["C"], profit_status=row["D"],
                            source_marker="-" if change is None else None))
    if not results:
        raise ValueError("No verifiable insurer rows")
    return results, average


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=YEARS, metavar="YEAR")
    parser.add_argument("--match", help="part of insurer or trading name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.match)
        if args.match is not None and not term:
            raise InputError("Supply an insurer name or omit --match")
        raw, _, final = nzfetch.fetch_bytes(URL, timeout=12, max_bytes=250_000, allowed_hosts={HOST})
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Unexpected workbook redirect")
        skipped = []
        rows, average = parse(raw, args.year, skipped)
        alternate = normalize_conjunctions(term)

        def matches(name):
            # A literal substring may start or end inside a word.
            text = plain(name)
            return term in text or alternate in normalize_conjunctions(text)

        selected = [r for r in rows if matches(r["insurer"]) or matches(r["trading_as"])]
        meta = dict(provenance(URL, OWNER, licence=TERMS), publication_url=PAGE, published="2026-02-17",
                    latest_data="2026", year=args.year, industry_average=average, note=NOTE,
                    unit="percent", total=len(rows) + len(skipped), returned=len(selected),
                    complete=not skipped, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if not selected:
            if skipped:
                return error_envelope(6, "Insurer unknown in partial workbook.", meta)
            return error_envelope(2, "No matching insurer in this edition. Omit --match for the list.", meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify premium workbook: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" not in argv and data["meta"].get("partial"):
        info = data["meta"]
        print(f"Partial results, {info['skipped_count']} skipped", *info["skipped"], sep=" | ", file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{year} | industry average {industry_average} | {returned}/{total} insurers".format(**info))
        print(NOTE)
        for row in data["results"]:
            print(row["insurer"], row["trading_as"] or "", row["premium_change"] or "unknown (-)",
                  row["membership"], row["profit_status"])
        print(OWNER, "| published {published} | retrieved {retrieved_at} | {source_url}".format(**info))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
