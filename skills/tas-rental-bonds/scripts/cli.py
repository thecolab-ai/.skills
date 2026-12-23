#!/usr/bin/env python3
"""Read one month of Tasmanian rental bond lodgements for a place."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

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
                if cell.find(NS + "f") is not None:
                    raise ValueError("unexpected spreadsheet formula")
                if kind == "s" and raw and raw.isdecimal():
                    raw = strings[int(raw)]
                elif kind != "n":
                    raise ValueError("unexpected spreadsheet cell type")
                values[key] = raw
            row.clear()
            yield int(number), values


OWNER = "Department of Justice (Tasmania)"
ORG = "department-of-justice-tasmania"
LICENCE = "CC BY 4.0, Department of Justice (Tasmania). Selected fields, amounts formatted in AUD."
CATALOGUE = ("https://data.gov.au/data/api/3/action/package_search?fq=organization%3Adepartment-of-justice-tasmania"
             "&q=%22Rental%20Bond%20and%20Rental%20Data%22&rows=100")
HEADERS = ("Suburb", "State", "Postcode", "Bond Amount", "Weekly Rent", "Bond Lodgement date",
           "Bond Activation date", "Number of Bedrooms", "Dwelling / Premises Type",
           "Length of Tenancy (In Months)", "Housing Type")
WARNING = ("Historical Active Bonds sheet by lodgement month. Includes community and private housing. "
           "Source values can be unusual. No current rent, tenancy status or market estimate.")


def resource(data, month):
    info = data["result"]
    packages = info["results"]
    if data["success"] is not True or not packages or len(packages) != info["count"]:
        raise ValueError("incomplete catalogue search")
    pattern = r"Rental Bond and Rental Data(?: for| -)?\s+" + month.strftime("%B") + r"\s*" + str(month.year)
    found = []
    for package in packages:
        if package["organization"]["name"] != ORG:
            raise ValueError("unexpected data publisher")
        for item in package["resources"]:
            if re.fullmatch(pattern, item["name"].strip(), re.I):
                if package["license_id"] != "cc-by-4.0" or item["state"] != "active":
                    raise ValueError("licence or resource state changed")
                found.append(item["url"])
    if len(found) != 1:
        raise ValueError("month unavailable or ambiguous in published data")
    if not re.fullmatch(r"https://data\.gov\.au/data/dataset/[a-z0-9-]+/resource/[a-f0-9-]+/download/[\w.-]+\.xlsx",
                        found[0], re.I):
        raise ValueError("expected an official XLSX download for this month")
    return found[0]


def amount(value):
    if not re.fullmatch(r"\d+(?:\.\d+)?", value):
        raise ValueError("missing or malformed AUD amount")
    raw = Decimal(value)
    cents = raw.quantize(Decimal("0.01"))
    if abs(raw - cents) > Decimal("0.000001"):
        raise ValueError("unexpected sub-cent amount")
    return float(cents)


def parse(body, month, query):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if len(set(book.namelist())) != len(book.namelist()) or sum(m.file_size for m in book.infolist()) > 20_000_000:
            raise ValueError("duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        props = workbook.find(NS + "workbookPr")
        if props is not None and props.get("date1904", "0") not in ("0", "false"):
            raise ValueError("unexpected spreadsheet date system")
        if [s.get("name") for s in workbook.iter(NS + "sheet")] != ["Active Bonds", "Closed Bonds"]:
            raise ValueError("unexpected workbook sheets")
        shared = ET.fromstring(book.read("xl/sharedStrings.xml"))
        strings = ["".join(s.itertext()) for s in shared.findall(NS + "si")]
        source = rows(book, 1, strings)
        title, headers = next(source, None), next(source, None)
        if not title or title[0] != 1 or title[1].get("A", "").strip() != "Active":
            raise ValueError("wrong bond sheet")
        if not headers or headers[0] != 2 or {k: v.strip() for k, v in headers[1].items()} != dict(zip("ABCDEFGHIJK", HEADERS)):
            raise ValueError("changed bond columns")
        matches = []
        count = 0
        conflicts = 0
        for expected, (number, row) in enumerate(source, start=3):
            if number != expected:
                raise ValueError("missing worksheet row")
            if not any(row.values()):
                continue
            if any(not row.get(k, "").strip() for k in "ABCDEFHIK"):
                raise ValueError(f"incomplete record at row {number}")
            if not re.fullmatch(r"7\d{3}", row["C"]) or not row["H"].isdecimal():
                raise ValueError(f"unrecognised location or bedrooms at row {number}")
            lodged = date(1899, 12, 30) + timedelta(days=int(float(row["F"])))
            if lodged.replace(day=1) != month:
                raise ValueError("lodgement outside requested month")
            count += 1
            conflict = row["B"].strip().casefold() != "tasmania"
            conflicts += int(conflict)
            if query not in (row["A"].strip().casefold(), row["C"]):
                continue
            matches.append({"suburb": row["A"].strip(), "postcode": row["C"], "dwelling": row["I"],
                            "state": row["B"], "state_conflict": conflict,
                            "bedrooms": int(row["H"]), "housing": row["K"],
                            "bond_aud": amount(row["D"]), "weekly_rent_aud": amount(row["E"])})
    if not count:
        raise ValueError("empty Active Bonds sheet")
    if not matches:
        raise InvalidInput("no active sheet records for that suburb or postcode and month")
    return count, matches, conflicts


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM")
    parser.add_argument("place", help="exact suburb or four-digit Tasmanian postcode")
    parser.add_argument("--json", action="store_true")
    meta = provenance(CATALOGUE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        query = args.place.strip().casefold()
        if not query or (query.isnumeric() and not re.fullmatch(r"7[0-9]{3}", query)):
            raise InvalidInput("supply a Tasmanian suburb or postcode")
        if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
            raise InvalidInput("supply YYYY-MM")
        month = date.fromisoformat(args.month + "-01")
        if month > datetime.now(ZoneInfo("Australia/Hobart")).date():
            raise InvalidInput("future lodgement month")
        data = nzfetch.fetch_json(CATALOGUE, timeout=14, allowed_hosts={"data.gov.au"}, max_bytes=3_000_000)
        url = resource(data, month)
        meta["source_url"] = url
        body, _, _ = nzfetch.fetch_bytes(url, timeout=14, allowed_hosts={"data.gov.au"}, max_bytes=2_000_000)
        count, result, conflicts = parse(body, month, query)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=args.month)
        warning = WARNING
        if conflicts:
            warning += (f" Sheet rows with a conflicting state label: {conflicts}."
                        " Actual location unknown for flagged rows.")
        meta.update(total=len(result), returned=len(result), complete=True, active_sheet_rows=count,
                    catalogue_url=CATALOGUE, state_conflicts_in_sheet=conflicts, warning=warning)
        return result_envelope(result, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Hobart time zone unavailable", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Bonds unknown: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, InvalidOperation,
            ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify bond report: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{m['latest_data']} · {m['total']} of {m['active_sheet_rows']} records")
        for r in data["results"]:
            flag = " (state conflict)" if r["state_conflict"] else ""
            print(f"{r['suburb']} {r['postcode']} · {r['state']}{flag} · {r['housing']} · {r['dwelling']} · {r['bedrooms']} bedrooms · "
                  f"AUD {r['weekly_rent_aud']:.2f}/week · bond AUD {r['bond_aud']:.2f}")
        print(m["warning"])
        print(f"{LICENCE}\n{m['source_url']} · retrieved {m['retrieved_at']}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
