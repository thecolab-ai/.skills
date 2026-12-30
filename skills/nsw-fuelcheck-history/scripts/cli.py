#!/usr/bin/env python3
"""Read station price updates from a NSW FuelCheck monthly file."""
import argparse
import csv
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

CATALOGUE = "https://www.data.nsw.gov.au/data/api/3/action/package_show?id=fuel-check"
HOSTS = {"data.nsw.gov.au", "www.data.nsw.gov.au"}
OWNER = "NSW Fair Trading"
LICENCE = "Creative Commons Attribution Share-Alike"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
HEADER = ["ServiceStationName", "Address", "Suburb", "Postcode", "Brand", "FuelCode", "PriceUpdatedDate", "Price"]
EPOCH = datetime(1899, 12, 30)
MAX_SIZE = 25_000_000


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_catalogue():
    body, _, final = nzfetch.fetch_bytes(CATALOGUE, allowed_hosts=HOSTS, timeout=10, max_bytes=1_000_000,
                                         accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(CATALOGUE), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc not in HOSTS
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Unexpected catalogue redirect")
    return json.loads(body.decode("utf-8"))


def resource(data, month):
    package = data["result"]
    if (data["success"] is not True or package["name"] != "fuel-check"
            or package["license_id"] != "cc-by-sa"):
        raise ValueError("Unexpected catalogue response or licence")
    if not isinstance(package["resources"], list) or not package["resources"]:
        raise ValueError("Missing FuelCheck catalogue resources")
    names = {month.strftime("%B %Y"), month.strftime("%b %Y")}
    matches = [r for r in package["resources"]
               if re.sub(r"^(?:Fuel\s*Check|Service Station &) Price History ", "",
                          r["name"].strip().removesuffix(".xlsx"), flags=re.I) in names]
    if len(matches) > 1:
        raise ValueError("Ambiguous month in catalogue")
    unsupported = "No supported monthly XLSX or CSV for that date. Check the FuelCheck catalogue."
    if not matches:
        raise Invalid(unsupported)
    label = matches[0]["format"].strip().upper()
    if label not in {"", "XLSX", "EXCEL (XLSX)", "EXCEL (.XLSX)", "EXCEL-XLSX", "CSV"}:
        raise Invalid(unsupported)
    url, size = matches[0]["url"], matches[0]["size"]
    parsed = urlsplit(url)
    suffix = ".csv" if label == "CSV" else ".xlsx"
    if (label == "CSV" and not parsed.path.lower().endswith(suffix)
            or not label and parsed.path.lower().endswith(".csv")):
        raise Invalid(unsupported)
    if (parsed.scheme != "https" or parsed.netloc not in HOSTS or not parsed.path.startswith("/data/dataset/")
            or not parsed.path.lower().endswith(suffix) or parsed.query or parsed.fragment
            or type(size) is not int or not 0 < size <= MAX_SIZE):
        raise ValueError("Unexpected file link or size")
    return url, size


def cell_value(cell, strings):
    value = (cell.findtext(NS + "v") or "").strip()
    if cell.get("t", "n") == "n":
        return value
    if cell.get("t") == "s" and value.isdecimal():
        try:
            return strings[int(value)].strip()
        except (IndexError, ValueError):
            pass
    return ""


def sheet_rows(stream, strings):
    number = 0
    header = None
    expected = None
    # Older reports put vertical station, fuel and timestamp merges after the data.
    legacy = None
    footer = False
    merged_until = [0] * 7
    for _, node in ET.iterparse(stream):
        if node.tag == NS + "dimension":
            match = re.fullmatch(r"A1:H(\d+)", node.get("ref", ""))
            if not match:
                raise ValueError("Expected eight workbook columns")
            expected = int(match[1])
        if legacy is not None and node.tag == NS + "mergeCell":
            if node.get("ref") == f"A{number}:H{number}" and legacy and legacy[-1] and not any(legacy[-1]):
                footer = True
                continue
            match = re.fullmatch(r"([A-G])(\d+):\1(\d+)", node.get("ref", ""))
            if not match or header is None:
                raise ValueError("Unexpected report merge")
            col = "ABCDEFG".index(match[1])
            start, end = int(match[2]), int(match[3])
            if not max(header, merged_until[col]) < start < end <= number:
                raise ValueError("Invalid or overlapping report merge")
            merged_until[col] = end
            anchor = legacy[start - header - 1]
            for row in legacy[start - header:end - header]:
                if row is not None:
                    if row[col]:
                        raise ValueError("Conflicting merged values")
                    row[col] = anchor[col] if anchor else ""
            node.clear()
            continue
        if node.tag != NS + "row":
            continue
        current = int(node.get("r", ""))
        if header is None:
            if not number < current <= 5:
                raise ValueError("Missing or misplaced FuelCheck header")
            number = current
            if not len(node):
                continue
        else:
            if current != number + 1:
                raise ValueError(f"Missing row at row {number + 1}")
            number = current
        width = len(node)
        if ((header is not None and width != 8)
                or any(cell.get("r") != f"{col}{number}" for col, cell in zip("ABCDEFGH", node))):
            if header is None:
                raise ValueError(f"Unexpected header cells at row {number}")
            # A sparse row cannot shift the columns of the next numbered row.
            node.clear()
            if legacy is None:
                yield number, None
            else:
                legacy.append(None)
            continue
        row = [cell_value(cell, strings) for cell in node]
        node.clear()
        if header is None:
            if width == 1 and row[0] == "Price History Checks":
                legacy = []
                continue
            if width == 1 and (row[0] == "FC-R07-Price History Checks" or row[0].startswith("Time run: ")):
                continue
            if width != 8 or row != HEADER:
                raise ValueError("Changed FuelCheck columns")
            header = number
        elif legacy is not None:
            legacy.append(row)
        else:
            yield number, row
    if header is None or number != expected:
        raise ValueError("Incomplete FuelCheck worksheet")
    if legacy is not None:
        if footer:
            legacy.pop()  # blank formatted footer
        yield from enumerate(legacy, header + 1)


def workbook_rows(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        sheets = [p for p in book.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", p)]
        if (sheets != ["xl/worksheets/sheet1.xml"] or sum(i.file_size for i in book.infolist()) > 180_000_000
                or book.getinfo("xl/sharedStrings.xml").file_size > 5_000_000):
            raise ValueError("Unexpected workbook size or sheets")
        settings = ET.fromstring(book.read("xl/workbook.xml")).find(NS + "workbookPr")
        if settings is not None and settings.get("date1904", "0") not in {"0", "false"}:
            raise ValueError("Unexpected Excel date system")
        strings = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        with book.open(sheets[0]) as stream:
            yield from sheet_rows(stream, strings)


def csv_rows(body):
    with io.TextIOWrapper(io.BytesIO(body), encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != HEADER:
            raise ValueError("Changed FuelCheck CSV columns")
        for number, row in enumerate(reader, 2):
            yield number, [cell.strip() for cell in row] if len(row) == 8 else None


def prices(body, args, is_csv=False):
    results, skipped = [], []
    count = 0
    for number, row in (csv_rows(body) if is_csv else workbook_rows(body)):
        count += 1
        if row is None:
            skipped.append(number)
            continue
        name, address, suburb, postcode, brand, code, serial, price = row
        # Exclude definite non-matches. An unreadable filter cell could hide a match.
        valid_postcode = re.fullmatch(r"[0-9]{4}", postcode)
        if (valid_postcode and postcode != args.postcode) or (code and code != args.fuel):
            continue
        try:
            if is_csv:
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", price):
                    raise ValueError("Invalid CSV price")
                updated = datetime.strptime(serial, "%Y-%m-%d %H:%M:%S")
            elif "/" in serial:
                updated = datetime.strptime(serial, "%d/%m/%Y %I:%M:%S %p")
            else:
                updated = EPOCH + timedelta(seconds=round(float(serial) * 86400))
            cents = float(price)
        except (ValueError, OverflowError):
            skipped.append(number)
            continue
        if (not (name and address and suburb and valid_postcode and code)
                or (updated.year, updated.month) != (args.month.year, args.month.month)
                or not 0 < cents < 999):
            skipped.append(number)
            continue
        results.append(dict(station=name, address=address, suburb=suburb, postcode=postcode,
                            brand=brand, fuel_code=code, cents_per_litre=cents,
                            price_updated=updated.isoformat()))
    if not count:
        raise ValueError("FuelCheck file contains no updates")
    if not results:
        if skipped:
            raise ValueError(f"No usable matching updates. Skipped {len(skipped)} rows starting at row {skipped[0]}")
        raise Invalid("No updates for that postcode and fuel in this file. Coverage unknown.")
    return sorted(results, key=lambda r: r["price_updated"]), count, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM")
    parser.add_argument("postcode", help="four digits")
    parser.add_argument("--fuel", type=str.upper, default="U91",
                        choices=("U91", "P95", "P98", "E10", "E85", "LPG", "DL", "PDL", "B20"))
    parser.add_argument("--json", action="store_true")
    url = CATALOGUE

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        else:
            print(message, file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise Invalid("Use a four-digit postcode")
        try:
            args.month = datetime.strptime(args.month, "%Y-%m")
        except ValueError:
            raise Invalid("Use YYYY-MM") from None
        data = fetch_catalogue()
        url, size = resource(data, args.month)
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=20, max_bytes=MAX_SIZE)
        target = urlsplit(final)
        if (target.scheme != "https" or target.netloc not in HOSTS or target.query
                or target.path != urlsplit(url).path):
            raise ValueError("Unexpected workbook redirect")
        meta = provenance(url, OWNER, licence=LICENCE)
        if len(body) != size:
            raise ValueError("Download differs from catalogue size")
        is_csv = target.path.lower().endswith(".csv")
        rows, total, skipped = prices(body, args, is_csv)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RuntimeError,
            csv.Error, zipfile.BadZipFile, EOFError, ET.ParseError, zlib.error) as exc:
        return fail(6, f"Invalid FuelCheck file or metadata: {exc}")

    meta.update(file_format="CSV" if is_csv else "XLSX", latest_data=rows[-1]["price_updated"],
                timezone=None, workbook_updates=total,
                partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped,
                returned=len(rows), paging_complete=True, scope="Historical updates only")
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {len(rows)} of {total} updates | {args.fuel} | AU c/L | time zone unspecified")
        if skipped:
            print(f"Partial result. Skipped {len(skipped)} unreadable updates in file rows {', '.join(map(str, skipped))}")
        for r in rows:
            print(f"{r['price_updated']}  {r['cents_per_litre']:5.1f}  {r['station']}  {r['address']}")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
