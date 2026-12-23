#!/usr/bin/env python3
"""Find schools in the WA Department of Education's Schools List."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Western Australian Department of Education"
URL = "https://apps.det.wa.edu.au/publicreports/SchoolsListExcel0880.xlsx"
LICENCE = "Creative Commons Attribution 4.0"
AWST = timezone(timedelta(hours=8), "AWST")
FIELDS = {
    "A": "Code", "C": "School Name", "D": "Street", "F": "Suburb", "G": "State", "H": "Postcode",
    "U": "Phone", "Y": "Education Region", "AB": "Broad Classification", "AE": "Classification Group",
    "AG": "Low Year", "AH": "High Year", "BN": "Total Students",
}
SEMESTER = "Currently active schools with student numbers as at census carried out "
SCOPE = ("Census totals include primary, full-time secondary and ungraded students. "
         "Excludes facilities without direct enrolments and schools closed since the census.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="school name substring of at least three characters")
    group.add_argument("--suburb", help="exact suburb in the street address")
    group.add_argument("--postcode", help="street address postcode")
    group.add_argument("--code", help="school code")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    for field in ("name", "suburb", "postcode", "code"):
        value = getattr(args, field)
        if value is None:
            continue
        value = value.strip().casefold()
        if field in ("code", "postcode") and not re.fullmatch("[0-9]{4}", value):
            raise InvalidInput(f"Supply a four-digit {field}")
        if not value or (field == "name" and len(value) < 3):
            raise InvalidInput("Supply a suburb or at least three characters of a school name")
        return field, value


def xml(book, name):
    info = book.getinfo(name)
    if info.file_size > 8_000_000 or info.flag_bits & 1:
        raise ValueError("Oversized or encrypted worksheet")
    body = book.read(name)
    if b"<!DOCTYPE" in body:
        raise ValueError("Unexpected XML declaration")
    return ET.fromstring(body)


def worksheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        names = book.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate workbook parts")
        workbook = xml(book, "xl/workbook.xml")
        if len(workbook.findall(".//{*}sheet")) != 1:
            raise ValueError("Expected one Schools List worksheet")
        props = workbook.find("{*}workbookPr")
        if props is not None and props.get("date1904", "0") not in ("0", "false"):
            raise ValueError("Unexpected Excel date system")
        strings = ["".join(s.itertext()).strip() for s in xml(book, "xl/sharedStrings.xml")]
        sheet = xml(book, "xl/worksheets/sheet1.xml")
    rows = []
    for number, row in enumerate(sheet.findall(".//{*}row"), 1):
        if row.get("r") != str(number):
            raise ValueError("Non-contiguous worksheet")
        values = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            ref = re.fullmatch(r"([A-Z]+)([0-9]+)", cell.get("r", ""))
            if not ref or ref[2] != str(number) or ref[1] in values:
                raise ValueError("Invalid worksheet cell reference")
            if ref[1] not in FIELDS:
                continue
            kind = cell.get("t", "n")
            if cell.find("{*}f") is not None or kind not in ("s", "n"):
                raise ValueError("Unexpected school data cell")
            if kind == "s":
                if not raw.isdigit() or int(raw) >= len(strings):
                    raise ValueError("Invalid school text reference")
                raw = strings[int(raw)]
            values[ref[1]] = raw
        rows.append(values)
    if len(rows) < 30 or rows[-1] != {"A": "Page 1"} or rows[27] != FIELDS:
        raise ValueError("Missing or changed school headings, records or footer")
    return rows


def school(row):
    if not all(row.get(col) for col in FIELDS):
        raise ValueError("Incomplete school record")
    if row["G"] != "WA" or not all(re.fullmatch("[0-9]{4}", row[k]) for k in ("A", "H")):
        raise ValueError("Invalid school code or address")
    if not re.fullmatch(r"[0-9]+(?:\.0+)?", row["BN"]):
        raise ValueError("Unexpected student total")
    return {
        "code": row["A"], "name": row["C"], "street": row["D"], "suburb": row["F"],
        "state": row["G"], "postcode": row["H"], "phone": None if row["U"] == "UNKNOWN" else row["U"],
        "education_region": row["Y"], "classification": row["AB"], "classification_group": row["AE"],
        "low_year": row["AG"], "high_year": row["AH"], "total_students": int(row["BN"].split(".")[0]),
    }


def lookup(body, field, value, today):
    rows = worksheet(body)
    stamp = rows[17]["A"]
    if not re.fullmatch(r"[0-9]{5}(?:\.0+)?", stamp):
        raise ValueError("Missing school report date")
    report = date(1899, 12, 30) + timedelta(days=int(float(stamp)))
    if not 0 <= (today - report).days <= 31:
        raise ValueError(f"Stale or future school report dated {report}")
    census = " ".join(rows[19]["A"].split())
    match = re.fullmatch(SEMESTER + r"(20[0-9]{2}) Semester ([12])", census)
    if not match or not report.year - 1 <= int(match[1]) <= report.year:
        raise ValueError("Missing or unexpected census semester")
    schools = [school(r) for r in rows[28:-1]]
    if len({s["code"] for s in schools}) != len(schools):
        raise ValueError("Duplicate school code")
    results = [s for s in schools if s[field].casefold() == value
               or (field == "name" and value in s["name"].casefold())]
    if not results:
        raise InvalidInput(f"No match in WA Schools List dated {report}")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=report.isoformat())
    meta.update(census_period=census.removeprefix(SEMESTER), directory_total=len(schools),
                matches=len(results), paging_finished=True, scope=SCOPE)
    return result_envelope(results, meta)


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        field, value = arguments(argv)
        body, _, _ = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=5_000_000, allowed_hosts={"apps.det.wa.edu.au"})
        return lookup(body, field, value, datetime.now(AWST).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, NotImplementedError, EOFError) as exc:
        return error_envelope(6, f"Invalid Schools List workbook: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f'{OWNER} | report {meta["latest_data"]} | census {meta["census_period"]}')
        print(f'{meta["matches"]} matches in {meta["directory_total"]} records. {SCOPE}')
        for r in data["results"]:
            print(f'{r["code"]} {r["name"]} | {r["classification"]} | {r["classification_group"]}')
            print(f'  {r["street"]}, {r["suburb"]} WA {r["postcode"]} | {r["phone"] or "phone unknown"}')
            print(f'  {r["education_region"]} | {r["low_year"]}–{r["high_year"]} | {r["total_students"]} students')
        print(f'{URL} | retrieved {meta["retrieved_at"]} | {LICENCE}')
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
