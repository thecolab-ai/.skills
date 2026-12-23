#!/usr/bin/env python3
"""Read national month-end stock volumes and consumption cover from Australian Petroleum Statistics."""
import argparse
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

NAME = "australian-petroleum-statistics"
API = "https://data.gov.au/data/api/3/action/package_show?id=" + NAME
PAGE = "https://data.gov.au/data/dataset/" + NAME
OWNER = "Australian Government Department of Climate Change, Energy, the Environment and Water"
LICENCE = "Australian Petroleum Statistics, Commonwealth of Australia. CC BY 4.0 with exclusions."
FETCH = dict(allowed_hosts={"data.gov.au"}, timeout=25)
PRODUCTS = {
    "crude": "Crude oil and refinery feedstocks",
    "lpg": "LPG",
    "petrol": "Automotive gasoline",
    "avgas": "Aviation gasoline",
    "jet": "Aviation turbine fuel",
    "diesel": "Diesel oil",
    "fuel-oil": "Fuel oil",
    "lubricants": "Lubricating oils, greases & basestocks",
    "other": "Other products",
}
TABS = {"Stock volume by product": "ML", "Consumption cover": "days"}
NOTE = ("Month-end stocks in Australia. Published consumption cover assumes unchanged "
        "consumption and no production or trade. No forecast or local availability implied.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def release(data, today):
    package = data["result"]
    if data["success"] is not True or package["name"] != NAME:
        raise ValueError("Unexpected petroleum catalogue")
    item, = [r for r in package["resources"] if r["url"].endswith(".xlsx")]
    match = re.fullmatch(r"Australian Petroleum Statistics - ([A-Za-z]+ [0-9]{4})", item["name"])
    if not match or not re.fullmatch(
            r"https://data\.gov\.au/data/dataset/[a-f0-9-]+/resource/[a-f0-9-]+/download/[a-z0-9-]+\.xlsx",
            item["url"]):
        raise ValueError("Unrecognised monthly release or download")
    period = datetime.strptime(match[1], "%B %Y").date()
    if (today.year - period.year) * 12 + today.month - period.month not in (1, 2, 3):
        raise ValueError(f"Stale or unfinished petroleum release for {period:%Y-%m}")
    return item["url"], period.isoformat()[:7]


def cells(row, strings):
    values = {}
    for cell in row.findall("{*}c"):
        col = re.fullmatch(r"([A-Z]+)([0-9]+)", cell.get("r", ""))
        if not col or col[2] != row.get("r") or col[1] in values:
            raise ValueError("Changed or duplicate cell address")
        value = cell.findtext("{*}v")
        if cell.get("t") == "s" and value and value.isdigit() and int(value) < len(strings):
            value = strings[int(value)]
        elif cell.get("t", "n") != "n":
            value = None
        values[col[1]] = value
    return values


def table(sheet, strings, unit, latest, skipped_rows):
    rows = sheet.findall("{*}sheetData/{*}row")
    header = cells(rows[0], strings)
    if header.get("A") != "Month":
        raise ValueError("Missing month header")
    columns = {}
    for key, name in PRODUCTS.items():
        columns[key], = [col for col, label in header.items() if label == f"{name} ({unit})"]
    data = {}
    release_row = None
    for row in rows[1:]:
        values = cells(row, strings)
        if not any(v is not None for v in values.values()):
            continue
        try:
            stamp = date(1899, 12, 30) + timedelta(days=int(values["A"]))
            if stamp.day != 1:
                raise ValueError("Not a monthly label")
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped_rows.append((unit, row.get("r")))
            continue
        month = stamp.isoformat()[:7]
        if month in data or month > latest:
            raise ValueError("Unexpected or duplicate month in stock table")
        data[month] = {key: values.get(col) for key, col in columns.items()}
        if month == latest:
            release_row = row.get("r")
    return data, release_row


def workbook(body, latest):
    with zipfile.ZipFile(BytesIO(body)) as book:
        if len(set(book.namelist())) != len(book.namelist()) or sum(
                part.file_size for part in book.infolist()) > 85_000_000:
            raise ValueError("Duplicate or oversized workbook parts")

        def xml(path):
            return ET.fromstring(book.read("xl/" + path))

        index = xml("workbook.xml")
        if any(prop.get("date1904", "0") not in ("0", "false") for prop in index.findall("{*}workbookPr")):
            raise ValueError("Changed spreadsheet date system")
        targets = {link.get("Id"): link.get("Target") for link in xml("_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in entry.findall(".//{*}t"))
                   for entry in xml("sharedStrings.xml")]
        tabs, release_rows, skipped = {}, {}, []
        for title, unit in TABS.items():
            sheet, = [s for s in index.findall("{*}sheets/{*}sheet") if s.get("name") == title]
            rid, = [value for key, value in sheet.items() if key.endswith("}id")]
            path = targets[rid]
            if not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", path):
                raise ValueError("Unexpected stock worksheet")
            tabs[unit], release_rows[unit] = table(xml(path), strings, unit, latest, skipped)
    # A missing date can be isolated if the other sheet confirms this
    # release at the same row. Never assign a date to the damaged values.
    for unit, number in release_rows.items():
        if number is None and not any((unit, n) in skipped for n in release_rows.values() if n):
            raise ValueError(f"Missing release month in {unit} table")
    return tabs, [f"{unit} row {n}" for unit, n in skipped]


def measure(value):
    if not value or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def select(tabs, month, product):
    if not any(month in data for data in tabs.values()):
        raise Invalid(f"No published data for {month}")
    rows, skipped = [], []
    for key, name in PRODUCTS.items():
        if product and key != product:
            continue
        values = {}
        for unit, data in tabs.items():
            values[unit] = measure(data.get(month, {}).get(key))
            if values[unit] is None:
                skipped.append(f"{name} ({unit})")
        rows.append(dict(month=month, product=key, product_name=name, stock_ml=values["ML"],
                         consumption_cover_days=values["days"]))
    if len(skipped) == 2 * len(rows):
        raise ValueError(f"No readable stock figures for {month}")
    return rows, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--product", choices=PRODUCTS, help="default all nine product groups")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Use --month YYYY-MM")
        catalogue = nzfetch.fetch_json(API, max_bytes=500000, **FETCH)
        url, latest = release(catalogue, today or datetime.now(timezone.utc).date())
        month = args.month or latest
        if month > latest:
            raise Invalid(f"Latest published month is {latest}")
        body, _, final = nzfetch.fetch_bytes(url, max_bytes=8000000, **FETCH)
        if final != url:
            raise ValueError("Unexpected workbook redirect")
        tables, skipped_rows = workbook(body, latest)
        if skipped_rows and not any(month in data for data in tables.values()):
            raise ValueError("Month unavailable and some month labels unreadable")
        rows, skipped = select(tables, month, args.product)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(catalogue=PAGE, total=len(rows), returned=len(rows), paging_complete=True,
                    partial=bool(skipped or skipped_rows), skipped_count=len(skipped) + len(skipped_rows),
                    skipped_cells=skipped, skipped_rows=skipped_rows, note=NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Petroleum data network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        code, message = 6, f"Cannot verify Australian Petroleum Statistics: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        def show(value):
            return "unknown" if value is None else f"{value:g}"

        for row in data["results"]:
            print(row["month"], row["product_name"], "|", show(row["stock_ml"]), "ML |",
                  show(row["consumption_cover_days"]), "days of consumption cover")
        print(m["returned"], "products.", NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped_cells"], *m["skipped_rows"])
        print(LICENCE, m["latest_data"], m["source_url"], m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
