#!/usr/bin/env python3
"""Read median and average taxable income for a postcode from ATO Table 8."""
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
RID = "4db4ef74-bd3e-47d0-a56e-29659f812c8a"
URL = (f"https://{HOST}/data/dataset/faea4485-f407-457d-97f8-3f0822ccd654/resource/{RID}/download/"
       "ts24individual08medianaveragetaxableincomestatepostcode.xlsx")
PAGE = f"https://{HOST}/data/dataset/taxation-statistics-2023-24/resource/{RID}"
OWNER = "Australian Taxation Office"
TERMS = "ATO Taxation statistics 2023–24. CC BY 2.5 Australia https://data.gov.au/data/dataset/taxation-statistics-2023-24"
NOTE = ("Fixed 2023-24 edition. Individual taxable income in AUD. "
        "Some returns are excluded. Postcodes may be grouped or omitted for privacy.")
YEARS = [f"{y}-{(y+1)%100:02d}" for y in (2003, *range(2013, 2024))]
COLUMNS = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["A" + c for c in "ABCDEFGHIJKL"]
COUNT = 2332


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
        return [read_rows(read(f"xl/worksheets/sheet{i}.xml"), strings) for i in (1, 2)]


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


def parse(raw, postcode):
    notes, rows = sheets(raw)
    if (notes[1]["A"] != "Taxation statistics 2023–24" or notes[2]["A"] != "Table 8: Individuals"
            or "privacy" not in notes[7]["B"] or "processed by 31 October 2025" not in notes[9]["B"]
            or "more than 200 lodgments" not in notes[10]["B"] or "2016–17 onwards" not in notes[11]["B"]):
        raise ValueError("Changed ATO edition or coverage notes")
    headers = ["State/ Territory", "Postcode2"]
    for year in YEARS:
        label = year.replace("-", "–")
        headers.extend([f"Individuals {label} no.", f"Median3 taxable income {label} $",
                        f"Average3 taxable income {label} $"])
    if (not rows[1]["A"].startswith("Taxation statistics 2023–24 Individuals: Median and average3 taxable income")
            or rows[2] != dict(zip(COLUMNS, headers, strict=True))
            or set(rows) != set(range(1, COUNT + 3))):
        raise ValueError("Changed postcode coverage, headings or units")
    seen = set()
    results = []
    for i in range(3, COUNT + 3):
        row = rows[i]
        if (row.keys() != rows[2].keys() or row["A"] not in ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
                or not re.fullmatch(r"[0-9]{3}" if row["A"] == "NT" else r"[0-9]{4}", row["B"])):
            raise ValueError("Incomplete or unexpected postcode row")
        code = row["B"].zfill(4)
        if code in seen:
            raise ValueError("Repeated postcode")
        seen.add(code)
        if code != postcode:
            continue
        for offset, year in enumerate(YEARS):
            start = 2 + offset * 3
            values = [row[c] for c in COLUMNS[start:start+3]]
            missing = values == ["na"] * 3
            if missing:
                count = median = average = None
            else:
                if not all(re.fullmatch(r"-?[0-9]+", v) for v in values):
                    raise ValueError("Missing or incomplete income data")
                count, median, average = map(int, values)
                if count < 200:
                    raise ValueError("Unexpected small count")
            results.append(dict(postcode=code, state=row["A"], income_year=year, individuals=count,
                                median_aud=median, average_aud=average, source_marker="na" if missing else None))
    if not results:
        raise InputError("Postcode absent from ATO Table 8. Coverage may be limited for privacy.")
    return results, [notes[i]["B"] for i in (7, 9, 10, 11)]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("postcode", help="four digits including leading zero")
    parser.add_argument("--year", choices=YEARS, help="income year, default all published years")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise InputError("Supply exactly four digits")
        raw, _, _ = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=1_000_000, allowed_hosts={HOST})
        rows, notes = parse(raw, args.postcode)
        selected = [r for r in rows if args.year is None or r["income_year"] == args.year]
        meta = dict(provenance(URL, OWNER, licence=TERMS), latest_data="2023-24", resource_url=PAGE,
                    edition=NOTE, coverage=notes, total=len(rows), returned=len(selected),
                    complete=True, postcodes_in_table=COUNT)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO postcode workbook: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        first = data["results"][0]
        print(OWNER, first["state"], first["postcode"], "| {returned}/{total} years".format(**info))
        print(NOTE)
        for row in data["results"]:
            if row["source_marker"]:
                print(row["income_year"], "unavailable (na)")
            else:
                print("{income_year} | {individuals} individuals | median AUD {median_aud} | "
                      "average AUD {average_aud}".format(**row))
        print(*info["coverage"], sep="\n")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
