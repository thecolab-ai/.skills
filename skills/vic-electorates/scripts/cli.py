#!/usr/bin/env python3
"""Find Victorian electoral districts, regions, councils and wards by locality or postcode."""
import argparse
from collections import Counter
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.vec.vic.gov.au"
ROOT = "https://" + HOST
URL = ROOT + "/enrolment/electoral-roll-statistics"
OWNER = "Victorian Electoral Commission"
LICENCE = "© Victorian Electoral Commission. CC BY 4.0 with exceptions. Selected and reformatted."
TITLE = "Victorian electorates spreadsheet"
HEADERS = ["Locality Name", "Post Code", "Municipality Name", "Ward Name", "LGA", "District Name",
           "District Code", "Region Name", "Region Code", "Property Count", "Elector Count"]
FIELDS = ["locality", "postcode", "municipality", "ward", "lga", "district", "district_code",
          "region", "region_code", "property_count", "elector_count"]
NOTE = ("Counts cover state enrolled electors only and properties (households) in each row. "
        "Localities and postcodes can cross boundaries. Individual address and enrolment unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def release(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (f"<h2>{TITLE}</h2>" not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete or unexpected download page")
    (path, month), = re.findall(r'<p><a href="(/-/media/[0-9a-f]{32}\.xlsx)">Victorian electorates spreadsheet'
                                r'</a>&nbsp;\(Excel, [\d.]+ KB\)\. Updated ([A-Za-z]+ \d{4})\.</p>', page)
    return ROOT + path, datetime.strptime(month, "%B %Y").date()


def cells(row, strings):
    number = row.attrib["r"]
    if row.get("hidden", "0") not in ("0", "false"):
        raise ValueError("Hidden row")
    values = {}
    for c in row.findall("{*}c"):
        address = re.fullmatch(r"([A-K])(\d+)", c.get("r", ""))
        if not address or address[2] != number or address[1] in values or c.find("{*}f") is not None:
            raise ValueError("Invalid address or unexpected formula")
        value = c.findtext("{*}v")
        if value is None:
            continue
        if c.get("t") == "s" and value.isdecimal() and int(value) < len(strings):
            value = strings[int(value)]
        elif c.get("t", "n") != "n":
            raise ValueError("Unreadable cell type")
        value = " ".join(value.replace("_x000D_", " ").split())
        if not value or "\ufffd" in value:
            raise ValueError("Blank or corrupted value")
        values[address[1]] = value
    return [values.get(c) for c in "ABCDEFGHIJK"]


def record(values):
    if (None in values or not re.fullmatch("[0-9]{4}", values[1]) or not re.fullmatch("[0-9]{5}", values[4])
            or not all(re.fullmatch("[0-9]+", values[i]) for i in (6, 8, 9, 10))):
        raise ValueError("Missing or invalid electorate, code or count")
    return dict(zip(FIELDS, values[:9] + [int(values[9]), int(values[10])]))


def workbook(data, month, today):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if sum(x.file_size for x in book.infolist()) > 24_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Oversized or repeated workbook parts")
        sheet, = ET.fromstring(book.read("xl/workbook.xml")).findall(".//{*}sheet")
        if sheet.get("name") != "Place_Names_Electronic" or sheet.get("state", "visible") != "visible":
            raise ValueError("Unexpected electorate sheet")
        bounds = ET.fromstring(book.read("xl/tables/table1.xml")).attrib["ref"]
        last = re.fullmatch(r"A3:K(\d+)", bounds)
        if not last or not 4 <= int(last[1]) <= 30000:
            raise ValueError("Unknown worksheet bounds")
        end = int(last[1])
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        xml = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    if xml.findtext("{*}sheetData") is None or xml.find("{*}dimension") is None or (
            xml.find("{*}dimension").get("ref") != f"A1:K{end}"):
        raise ValueError("Inconsistent sheet dimensions")
    source = xml.findall("{*}sheetData/{*}row")
    rows = {int(row.attrib["r"]): row for row in source}
    if len(rows) != len(source) or not all(1 <= i <= end for i in rows):
        raise ValueError("Repeated or out-of-range worksheet rows")
    if (cells(rows[1], strings)[0] != "Victorian Electorates by Locality and Postcode"
            or cells(rows[3], strings) != HEADERS):
        raise ValueError("Changed title or columns")
    title = cells(rows[2], strings)[0] or ""
    label = re.fullmatch(r"Count of Electors and Properties \(households\) for State Enrolled Electors ONLY as at (.+)", title)
    if not label:
        raise ValueError("Unverified count scope or date")
    stamp = datetime.strptime(label[1], "%d %b %Y").date()
    if stamp > today or stamp.replace(day=1) != month:
        raise ValueError("Inconsistent or future workbook date")
    valid, skipped = [], []
    for pos in range(4, end + 1):
        try:
            if pos not in rows:
                raise ValueError("Missing worksheet row")
            values = cells(rows[pos], strings)
            valid.append((pos, tuple(values[:9]), record(values)))
        except ValueError as exc:
            skipped.append(dict(row=pos, reason=str(exc)))
    counts = Counter(key for _, key, _ in valid)
    results = []
    for pos, key, item in valid:
        if counts[key] != 1:
            skipped.append(dict(row=pos, reason="Repeated electorate combination"))
        else:
            results.append(item)
    if not results:
        raise ValueError("No verifiable locality records")
    return stamp, results, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="Exact locality or four-digit postcode")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = " ".join(args.place.casefold().split())
        if not (re.fullmatch("[0-9]{4}", term) or any(c.isalpha() for c in term)):
            raise Invalid("Enter a locality or four-digit postcode")
        today = today or datetime.now(ZoneInfo("Australia/Melbourne")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        link, month = release(page)
        data, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=20, max_bytes=3_000_000)
        stamp, rows, skipped = workbook(data, month, today)
        selected = [r for r in rows if term in (r["locality"].casefold(), r["postcode"])]
        stale = (today - stamp).days > 120
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        note = NOTE + (" Over 120 days old. Current boundaries unknown." if stale else "")
        meta.update(workbook_url=final, total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped) or stale, skipped=skipped, skipped_count=len(skipped), stale=stale, note=note)
        if not selected:
            return error_envelope(6 if meta["partial"] else 2, "No matching locality or postcode in readable rows", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify electorate workbook: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "as at", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["workbook_url"], m["returned"], "of", m["total"], "rows.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for r in data["results"]:
            print(r["locality"], r["postcode"], "|", r["municipality"], "| ward", r["ward"], "| LGA", r["lga"])
            print("  District", r["district"], r["district_code"], "| region", r["region"], r["region_code"],
                  "| properties", r["property_count"], "| electors", r["elector_count"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
