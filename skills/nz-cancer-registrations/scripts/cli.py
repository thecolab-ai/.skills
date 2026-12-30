#!/usr/bin/env python3
"""Historical cancer registrations by NZ health district, sex and year."""
import argparse
from collections import Counter
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

TABLE = "https://figure.nz/table/2CJkHJe1XaAhyRsD"
URL = TABLE + "/download-source-dataset"
PUBLISHER = "Health New Zealand via Figure.NZ"
LICENCE = "CC BY 4.0, Health New Zealand via Figure.NZ. Extracted and reformatted."
HEADER = ["Year", "Cancer type", "District", "Number", "Rate", "Pop count", "Lower interval", "Upper interval", "Sex"]
COMMON = "Common_cancers_over_time"
NATIONAL = "Registrations_all nz"
DISTRICT = "Registrations_by_District"
HEADERS = {COMMON: HEADER,
           NATIONAL: ["Year", "Grouping variable", "Grouping value", *HEADER[3:8]],
           DISTRICT: ["Year", "Sex", "District", *HEADER[3:8]]}
SEX = {"all": "AllSex", "male": "Male", "female": "Female"}
NOTE = ("Historical workbook only. Newer or revised Health NZ releases may exist. "
        "Counts are registered primary tumours, not unique people. Rates and intervals are per 100,000, "
        "age-standardised to the WHO World Standard Population. Small counts can give unstable rates. "
        "S means the workbook supplies no numeric rate. AllSex overlaps sex-specific rows. Do not sum them.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def district_key(value):
    key = plain(value).replace(" & ", " and ")
    return "all new zealand" if key in ("nz", "new zealand") else key


def matches_cancer(query, label):
    name, _, code = plain(label).partition(" (")
    return query in (name, name + " cancer", plain(label), code.removesuffix(")"))


def fields(row, number, strings, width):
    cells = list(row.findall("{*}c"))
    if (row.get("hidden") in ("true", "1") or len(cells) != width
            or row.get("r") != str(number)):
        raise ValueError("Hidden or incomplete row")
    values = []
    for col, cell in zip("ABCDEFGHI", cells):
        if cell.get("r") != f"{col}{number}" or cell.find("{*}f") is not None:
            raise ValueError("Unexpected cell reference or formula")
        value = cell.findtext("{*}v", "")
        if cell.get("t") == "s" and value.isdigit() and int(value) < len(strings):
            value = strings[int(value)]
        elif cell.get("t", "n") != "n":
            raise ValueError("Unreadable cell")
        if not value.strip() or "\ufffd" in value:
            raise ValueError("Missing or damaged value")
        values.append(value.strip())
    return values


def record(values, today, sheet):
    if sheet == COMMON:
        stamp, cancer, district, count, rate, pop, lower, upper, sex = values
        if not re.fullmatch(r".+ \(C[0-9A-Z ,\-]+\)", cancer):
            raise ValueError("Invalid cancer label")
    else:
        cancer = "All cancers"
        stamp, sex, district, count, rate, pop, lower, upper = values
        if sheet == NATIONAL:
            if sex == "Overview" and district == "Total":
                sex = "AllSex"
            elif sex == "Sex" and district in ("Male", "Female"):
                sex = district
            elif sex in ("DHB", "Life stage", "Deprivation Quintile", "Prioritised ethnicity",
                         "Ethnicity Maori/non-Maori"):
                return None
            else:
                raise ValueError("Unexpected national grouping")
            district = "All New Zealand"
        elif district == "All New Zealand":
            # The district sheet's national subtotals differ from the overview.
            return None
    if (not re.fullmatch("20[0-9]{2}", stamp) or int(stamp) >= today.year
            or sex not in SEX.values() or not re.fullmatch("[0-9]{1,8}", count)
            or not re.fullmatch("[1-9][0-9]{0,8}", pop)):
        raise ValueError("Invalid group, year or count")
    missing = (rate, lower, upper) == ("S", "S", "S")
    if missing:
        rate = lower = upper = None
    else:
        if not all(re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]+)?", v) for v in (rate, lower, upper)):
            raise ValueError("Unknown rate or interval marker")
        rate, lower, upper = map(float, (rate, lower, upper))
        if not lower <= rate <= upper:
            raise ValueError("Inconsistent interval")
    return dict(year=int(stamp), district=district, cancer=cancer, sex=sex,
                registrations=int(count), population=int(pop), rate_per_100000=rate,
                lower_interval=lower, upper_interval=upper, rate_marker="S" if missing else None)


def workbook(raw, today, name=COMMON):
    header = HEADERS[name]
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def part(name):
            path = "xl/" + name
            if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 10_000_000:
                raise ValueError("Missing or oversized workbook part")
            return archive.read(path)

        book = ET.fromstring(part("workbook.xml"))
        sheet, = [s for s in book.findall(".//{*}sheet") if s.get("name") == name
                  and s.get("state", "visible") == "visible"]
        rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        links = ET.fromstring(part("_rels/workbook.xml.rels"))
        target, = [r.get("Target", "") for r in links if r.get("Id") == rid]
        if not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", target):
            raise ValueError("Unexpected common cancer sheet link")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in ET.fromstring(part("sharedStrings.xml"))]
        content = part(target)

    records, skipped, count, expected = [], [], 0, None
    for _, row in ET.iterparse(io.BytesIO(content)):
        tag = row.tag.split("}")[-1]
        if tag == "dimension":
            expected = row.get("ref")
        if tag != "row":
            continue
        count += 1
        if count == 1:
            if fields(row, count, strings, len(header)) != header:
                raise ValueError("Changed registration columns")
        else:
            try:
                item = record(fields(row, count, strings, len(header)), today, name)
                if item is not None:
                    records.append((count, item))
            except ValueError as exc:
                skipped.append(dict(row=count, reason=str(exc)))
        row.clear()
    if expected != f"A1:{'ABCDEFGHI'[len(header)-1]}{count}" or not records:
        raise ValueError(f"Incomplete registration sheet {name}")

    # Use the same equivalences as the filters, retaining original display labels.
    district_keys = {d: district_key(d) for d in {r["district"] for _, r in records}}
    cancer_keys = {c: plain(c) for c in {r["cancer"] for _, r in records}}

    def key(r):
        return r["year"], district_keys[r["district"]], cancer_keys[r["cancer"]], r["sex"]

    keys = Counter(key(r) for _, r in records)
    verified = []
    for line, r in records:
        if keys[key(r)] != 1:
            skipped.append(dict(row=line, reason="Duplicate district, year, cancer and sex"))
        else:
            verified.append(r)
    if not verified:
        raise ValueError("No verifiable registration rows")
    years = {r["year"] for r in verified}
    districts = {district_keys[r["district"]] for r in verified}
    groups = {(cancer_keys[r["cancer"]], r["sex"]) for r in verified}
    if years != set(range(min(years), max(years) + 1)) or (name == COMMON and "all new zealand" not in districts):
        raise ValueError("Incomplete historical series")
    if name != COMMON:
        groups = {("All cancers", sex) for sex in SEX.values()}
    uneven = len(verified) != len(years) * len(districts) * len(groups)
    return verified, skipped, uneven


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, required=True, help="Historical registration year")
    parser.add_argument("--district", default="All New Zealand", help="Exact health district")
    parser.add_argument("--cancer", help="Name, complete code or 'all' for published all-cancer totals")
    parser.add_argument("--sex", choices=SEX, help="Published group. Omit for all available groups")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        district = district_key(args.district)
        cancer = plain(args.cancer)
        if not district or (args.cancer is not None and not cancer):
            raise Invalid("Supply nonblank filters")
        sheet = COMMON
        if cancer in ("all", "all cancers"):
            sheet = NATIONAL if district == "all new zealand" else DISTRICT
        meta["worksheet"] = sheet
        raw, _, final = nzfetch.fetch_bytes(URL, timeout=20, max_bytes=3_000_000, allowed_hosts={"figure.nz"})
        if final != URL:
            raise ValueError("Unexpected registration workbook redirect")
        rows, skipped, uneven = workbook(raw, nztime.now().date(), sheet)
        years = {r["year"] for r in rows}
        if args.year not in years:
            if skipped:
                raise ValueError("Cannot verify year in incomplete workbook")
            raise Invalid(f"Historical workbook covers {min(years)} to {max(years)}")
        districts = sorted({r["district"] for r in rows})
        if district not in {district_key(d) for d in districts}:
            if skipped:
                raise ValueError("Cannot verify district in incomplete workbook")
            raise Invalid("Choose a district from " + ", ".join(districts))
        selected = [r for r in rows if r["year"] == args.year and district_key(r["district"]) == district
                    and (not args.sex or SEX[args.sex] == r["sex"])
                    and (sheet != COMMON or not cancer or matches_cancer(cancer, r["cancer"]))]
        if not selected:
            if uneven or skipped:
                raise ValueError("Cannot verify selection in incomplete workbook")
            raise Invalid("No published cancer and sex combination for this selection")
        unavailable = sum(r["rate_marker"] is not None for r in selected)
        meta.update(table=TABLE, latest_data=str(max(years)), first_year=min(years), year=args.year,
                    total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or uneven or unavailable), skipped=skipped, skipped_count=len(skipped),
                    uneven_coverage=uneven, unavailable_rates=unavailable, note=NOTE)
        if sheet != COMMON:
            meta["note"] += " National totals use the overview and sex series. District subtotals can differ."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify historical cancer registrations: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
