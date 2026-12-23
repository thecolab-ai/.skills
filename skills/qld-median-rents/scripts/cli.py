#!/usr/bin/env python3
"""Read the latest Queensland RTA postcode medians and bonds lodged."""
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
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.rta.qld.gov.au/sites/default/files/2023-04/rta-bond-statistics.xlsx"
OWNER = "Residential Tenancies Authority, Queensland"
LICENCE = "CC BY 4.0, © The State of Queensland (Residential Tenancies Authority)"
AEST = timezone(timedelta(hours=10))
DWELLINGS = ("Flat 1", "Flat 2", "Flat 3", "House 2", "House 3", "House 4",
             "Townhouse 2", "Townhouse 3")
QUARTERS = {"Mar": (3, 31), "Jun": (6, 30), "Sep": (9, 30), "Dec": (12, 31)}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def rows(book, sheet, strings):
    with book.open(f"xl/worksheets/sheet{sheet}.xml") as src:
        for _, row in ET.iterparse(src):
            if row.tag != NS + "row":
                continue
            number = row.attrib["r"]
            values = {}
            for cell in row.findall(NS + "c"):
                key = cell.attrib["r"].removesuffix(number)
                if key in values or not re.fullmatch("[A-Z]+", key):
                    raise ValueError("invalid or duplicate column")
                raw = cell.findtext(NS + "v")
                kind = cell.get("t", "n")
                if kind == "s" and raw and raw.isdecimal():
                    raw = strings[int(raw)]
                elif kind != "n" or cell.find(NS + "f") is not None:
                    raise ValueError("unexpected spreadsheet cell type")
                values[key] = raw
            row.clear()
            yield int(number), values


def reporting_period(contents, today):
    if (contents[6]["F"], contents[6]["G"]) != ("Latest time period", "Last update"):
        raise ValueError("changed contents columns")
    terms = urlsplit(contents[23]["E"])
    if terms.hostname != "creativecommons.org" or terms.path != "/licenses/by/4.0/":
        raise ValueError("workbook reuse terms changed")
    rent, bonds = contents[7], contents[8]
    if (rent["C"], bonds["C"]) != ("Postcode - Median rents", "Postcode - Bonds lodged"):
        raise ValueError("changed postcode datasets")
    if (rent["F"], rent["G"]) != (bonds["F"], bonds["G"]):
        raise ValueError("mismatched reporting periods")
    month, year = rent["F"].split(" Qtr ")
    end = date(int(year), *QUARTERS[month])
    updated = date(1899, 12, 30) + timedelta(days=int(rent["G"]))
    if not end <= updated <= today or (today - end).days > 135:
        raise ValueError(f"stale or inconsistent quarter ending {end}, updated {updated}")
    return month, year, updated.isoformat()


def postcode_data(source, month, year, bonds):
    headings = {}
    data = {}
    column = None
    title = "Bonds lodged" if bonds else "Median rents"
    expected = set(DWELLINGS)
    if bonds:
        expected.update(("Other", "All dwellings"))
    for number, row in source:
        if number < 9:
            headings[number] = row
            continue
        if column is None:
            if (headings[2]["B"] != title + ", by Postcode" or
                    (headings[5]["C"], headings[5]["D"]) != ("Postcode", "Dwelling")):
                raise ValueError(f"changed {title} headings")
            months = {k: v for k, v in headings[6].items() if v}
            years = {k: v for k, v in headings[7].items() if v}
            if not months or months.keys() != years.keys():
                raise ValueError("incomplete quarter headings")
            column = max(months, key=lambda k: (len(k), k))
            if months[column] != month or years[column] != year:
                raise ValueError("latest column disagrees with contents")
        postcode, dwelling, raw = row["C"], row["D"], row[column]
        group = data.setdefault(postcode, {})
        if not re.fullmatch("[0-9]{4}", postcode) or dwelling not in expected or dwelling in group:
            raise ValueError(f"invalid or duplicate {title} record")
        if raw is not None and (not raw.isdecimal() or (not bonds and int(raw) == 0)):
            raise ValueError(f"invalid {title} figure")
        group[dwelling] = int(raw) if raw is not None else None
    if not data or any(set(group) != expected for group in data.values()):
        raise ValueError(f"incomplete {title} sheet")
    if not any(value is not None for group in data.values() for value in group.values()):
        raise ValueError(f"empty {title} column")
    return data


def parse(body, postcode, today):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(item.file_size for item in book.infolist()) > 120_000_000):
            raise ValueError("duplicate or oversized workbook entries")
        strings = ["".join(el.itertext()) for el in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        contents = dict(rows(book, 1, strings))
        month, year, updated = reporting_period(contents, today)
        rents = postcode_data(rows(book, 2, strings), month, year, False)
        bonds = postcode_data(rows(book, 3, strings), month, year, True)
    if rents.keys() != bonds.keys():
        raise ValueError("postcode coverage differs across sheets")
    if postcode not in rents:
        raise InvalidInput(f"Postcode {postcode} absent from RTA postcode sheets")
    records = [dict(postcode=postcode, dwelling=key, median_aud_per_week=rents[postcode][key],
                    new_bonds_lodged=bonds[postcode][key]) for key in DWELLINGS]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=f"{month} Qtr {year}")
    meta.update(updated=updated, total=len(records), complete=True,
                missing_medians=sum(r["median_aud_per_week"] is None for r in records),
                missing_bond_counts=sum(r["new_bonds_lodged"] is None for r in records))
    return result_envelope(records, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("postcode", help="four-digit RTA postcode")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        postcode = parser.parse_args(argv).postcode
        if not re.fullmatch("[0-9]{4}", postcode):
            raise InvalidInput("supply a four-digit postcode")
        body, _, _ = nzfetch.fetch_bytes(URL, timeout=30, max_bytes=12_000_000,
                                         allowed_hosts={"www.rta.qld.gov.au"})
        return parse(body, postcode, datetime.now(AEST).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify RTA workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"RTA postcode {data['results'][0]['postcode']} · {meta['latest_data']} · all {meta['total']} rent categories")
        print("Dwelling        Median AUD/week   New bonds lodged")
        for r in data["results"]:
            rent, count = r["median_aud_per_week"], r["new_bonds_lodged"]
            print(f"{r['dwelling']:15} {rent if rent is not None else 'unknown':>15} {count if count is not None else 'unknown':>18}")
        print(f"Updated {meta['updated']} · retrieved {meta['retrieved_at']}")
        print(LICENCE, URL, sep="\n")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
