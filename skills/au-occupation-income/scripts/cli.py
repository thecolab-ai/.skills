#!/usr/bin/env python3
"""Read income statistics for a named occupation or code from ATO Table 15A."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "data.gov.au"
RID = "3286e287-ee87-4be4-87b2-56c5c6602009"
URL = (f"https://{HOST}/data/dataset/faea4485-f407-457d-97f8-3f0822ccd654/resource/{RID}/download/"
       "ts24individual15occupationsex.xlsx")
PAGE = f"https://{HOST}/data/dataset/taxation-statistics-2023-24/resource/{RID}"
OWNER = "Australian Taxation Office"
TERMS = "ATO Taxation statistics 2023–24. CC BY 2.5 Australia https://data.gov.au/data/dataset/taxation-statistics-2023-24"
NOTE = ("Fixed 2023-24 national return data processed by 31 October 2025, potentially incomplete. "
        "AUD for the income year. Individual count covers the row, not each measure. "
        "Salary or wages exclude zero reports. Taxable and total income include reported zeros. "
        "Codes can span occupations. Some data grouped or omitted for privacy. "
        "ATO includes unknown or indeterminate sex in Male. No current pay information.")
COLUMNS = "ABCDEFGHIJ"
HEADERS = ["Occupation - unit group1", "Occupation1", "Sex4", "Individuals no.",
           "Average taxable income2,5 $", "Median taxable income2,5 $", "Average salary or wage income5 $",
           "Median salary or wage income5 $", "Average total income2,5 $", "Median total income2,5 $"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def sheets(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        notes = read_rows(read("xl/worksheets/sheet1.xml"), strings)
        sheet = read("xl/worksheets/sheet2.xml")
        rows = read_rows(sheet, strings)
        ref = sheet.find("{*}dimension")
        if ref is None or ref.get("ref") != f"A1:J{len(rows)}" or list(rows) != list(range(1, len(rows) + 1)):
            raise ValueError("Incomplete occupation worksheet")
        return notes, rows


def read_rows(xml, strings):
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Duplicate worksheet row")
        fields = {}
        for cell in row.findall("{*}c"):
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
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())
        rows[index] = fields
    return rows


def amount(value):
    if not re.fullmatch(r"-?\d{1,10}(?:\.\d{1,16})?", value):
        raise ValueError("Missing or invalid amount")
    number = float(value)
    if abs(number - round(number, 2)) > 1e-7:
        raise ValueError("Unexpected precision")
    return f"{number:.2f}"


def parse(raw):
    notes, rows = sheets(raw)
    if (notes[1]["A"] != "Taxation statistics 2023–24" or notes[2]["A"] != "Table 15: Individuals"
            or "privacy" not in notes[7]["B"] or "more than one occupation" not in notes[9]["B"]
            or "processed by 31 October 2025" not in notes[11]["B"]
            or "assumed to be male" not in notes[12]["B"] or "whether the value was zero or not" not in notes[13]["B"]
            or "salary or wages" not in notes[13]["B"] or "value was not zero" not in notes[13]["B"]):
        raise ValueError("Changed ATO edition or coverage notes")
    if (rows[1]["A"] != "Taxation statistics 2023–24 Individuals: Average and median taxable income, "
            "salary or wages, and total income2,5, by occupation1 and sex4, 2023–24 income year3"
            or rows[2] != dict(zip(COLUMNS, HEADERS, strict=True))):
        raise ValueError("Changed table title, headings or units")
    groups = {}
    seen = set()
    for i in range(3, len(rows) + 1):
        row = rows[i]
        code, name = row["B"].split(" ", 1)
        sex = row["C"]
        if (set(row) != set(COLUMNS) or not re.fullmatch(r"\d{4} .+", row["A"])
                or not re.fullmatch(r"\d{6}|0", code) or not name or sex not in ("Female", "Male", "Total")
                or not re.fullmatch(r"[1-9]\d*", row["D"]) or (code, sex) in seen):
            raise ValueError("Unexpected occupation or repeated sex category")
        seen.add((code, sex))
        group = groups.setdefault(code, {})
        if group and next(iter(group.values()))["occupation"] != name:
            raise ValueError("Conflicting occupation names")
        income = {}
        for label, avg, med in [("salary_or_wages", "G", "H"), ("taxable_income", "E", "F"),
                                ("total_income", "I", "J")]:
            income[label] = dict(average_aud=amount(row[avg]), median_aud=amount(row[med]))
        group[sex] = dict(code=code, occupation=name, sex=sex, individuals=int(row["D"]), **income)
    if not groups or any("Total" not in g for g in groups.values()):
        raise ValueError("Missing occupation totals")
    return groups


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("occupation", help="six-digit occupation code or part of published title")
    parser.add_argument("--sex", choices=("total", "female", "male"), default="total")
    parser.add_argument("--limit", type=int, default=10, help="1 to 50")
    parser.add_argument("--offset", type=int, default=0, help="rows to skip")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = " ".join(args.occupation.casefold().split())
        if not term or (term.isdecimal() and not re.fullmatch(r"\d{6}", term)):
            raise InputError("Supply a six-digit occupation code or job title")
        if not 1 <= args.limit <= 50 or args.offset < 0:
            raise InputError("Use a limit of 1 to 50 and a nonnegative offset")
        raw, _, _ = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=1_000_000, allowed_hosts={HOST})
        groups = parse(raw)
        sex = args.sex.title()
        matched = [g for code, g in groups.items() if code != "0" and
                   (code == term if term.isdecimal() else term in g["Total"]["occupation"].casefold())]
        results = [g[sex] for g in matched if sex in g]
        if not results:
            raise InputError("No matching published occupation and sex. Some data are grouped or omitted.")
        if args.offset >= len(results):
            raise InputError(f"Offset outside {len(results)} matches")
        selected = results[args.offset:args.offset + args.limit]
        end = args.offset + len(selected)
        meta = dict(provenance(URL, OWNER, licence=TERMS), latest_data="2023-24", resource_url=PAGE,
                    coverage=NOTE, sex=sex, total=len(results), returned=len(selected),
                    matches_without_sex_row=len(matched) - len(results), offset=args.offset,
                    next_offset=end if end < len(results) else None, paging_complete=end == len(results))
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO occupation workbook: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, "| Table 15A | {returned}/{total} matches | offset {offset}".format(**info))
        print(NOTE)
        if info["matches_without_sex_row"]:
            print(info["matches_without_sex_row"], "other matching titles lack the requested breakdown.")
        for row in data["results"]:
            print("{code} {occupation} | {sex} | {individuals} individuals".format(**row))
            for key in ("salary_or_wages", "taxable_income", "total_income"):
                print(key.replace("_", " "), "| median AUD {median_aud} | average AUD {average_aud}".format(**row[key]))
        if info["next_offset"] is not None:
            print("More matches at --offset", info["next_offset"])
        print("{source_url} | retrieved {retrieved_at}".format(**info))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
