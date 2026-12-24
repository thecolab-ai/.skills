#!/usr/bin/env python3
"""Read station price updates from a NSW FuelCheck monthly workbook."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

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


def resource(data, month):
    package = data["result"]
    if (data["success"] is not True or package["name"] != "fuel-check"
            or package["license_id"] != "cc-by-sa"):
        raise ValueError("Unexpected catalogue response or licence")
    names = {month.strftime("%B %Y"), month.strftime("%b %Y")}
    matches = [r for r in package["resources"]
               if re.sub(r"^Fuel\s*Check Price History ", "", r["name"].strip(), flags=re.I) in names]
    if len(matches) > 1:
        raise ValueError("Ambiguous month in catalogue")
    unsupported = "No supported monthly XLSX for that date. Check the FuelCheck catalogue."
    if not matches:
        raise Invalid(unsupported)
    label = matches[0]["format"].strip().upper()
    if label not in {"", "XLSX", "EXCEL (XLSX)", "EXCEL (.XLSX)", "EXCEL-XLSX"}:
        raise Invalid(unsupported)
    url, size = matches[0]["url"], matches[0]["size"]
    parsed = urlsplit(url)
    if not label and parsed.path.lower().endswith(".csv"):
        raise Invalid(unsupported)
    if (parsed.scheme != "https" or parsed.netloc not in HOSTS or not parsed.path.startswith("/data/dataset/")
            or not parsed.path.lower().endswith(".xlsx") or parsed.query or parsed.fragment
            or type(size) is not int or not 0 < size <= MAX_SIZE):
        raise ValueError("Unexpected workbook link or file size")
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
    for _, node in ET.iterparse(stream):
        if node.tag == NS + "dimension":
            match = re.fullmatch(r"A1:H(\d+)", node.get("ref", ""))
            if not match:
                raise ValueError("Expected eight workbook columns")
            expected = int(match[1])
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
            if current != number + 1 or len(node) != 8:
                raise ValueError(f"Missing row or column at row {number + 1}")
            number = current
        row = []
        for column, cell in zip("ABCDEFGH", node):
            if cell.get("r") != f"{column}{number}":
                raise ValueError(f"Expected cell {column}{number}")
            row.append(cell_value(cell, strings))
        width = len(node)
        node.clear()
        if header is None:
            if width == 1 and (row[0] == "FC-R07-Price History Checks" or row[0].startswith("Time run: ")):
                continue
            if width != 8 or row != HEADER:
                raise ValueError("Changed FuelCheck columns")
            header = number
        else:
            yield number, row
    if header is None or number == header or number != expected:
        raise ValueError("Empty or incomplete FuelCheck worksheet")


def prices(body, args):
    results = []
    skipped = []
    count = 0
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
            for number, row in sheet_rows(stream, strings):
                name, address, suburb, postcode, brand, code, serial, price = row
                count += 1
                # Exclude definite non-matches. An unreadable filter cell could hide a match.
                valid_postcode = re.fullmatch(r"[0-9]{4}", postcode)
                if (valid_postcode and postcode != args.postcode) or (code and code != args.fuel):
                    continue
                try:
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
                        choices=("U91", "P95", "P98", "E10", "E85", "LPG", "DL", "PDL"))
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
        data = nzfetch.fetch_json(CATALOGUE, allowed_hosts=HOSTS, timeout=10, max_bytes=1_000_000)
        url, size = resource(data, args.month)
        body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=20, max_bytes=MAX_SIZE)
        meta = provenance(url, OWNER, licence=LICENCE)
        if len(body) != size:
            raise ValueError("Download differs from catalogue size")
        rows, total, skipped = prices(body, args)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RuntimeError,
            zipfile.BadZipFile, EOFError, ET.ParseError, zlib.error) as exc:
        return fail(6, f"Invalid FuelCheck workbook or metadata: {exc}")

    meta.update(latest_data=rows[-1]["price_updated"], timezone=None, workbook_updates=total,
                partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped,
                returned=len(rows), paging_complete=True, scope="Historical updates only")
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {len(rows)} of {total} updates | {args.fuel} | AU c/L | time zone unspecified")
        if skipped:
            print(f"Partial result. Skipped {len(skipped)} unreadable updates in worksheet rows {', '.join(map(str, skipped))}")
        for r in rows:
            print(f"{r['price_updated']}  {r['cents_per_litre']:5.1f}  {r['station']}  {r['address']}")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
