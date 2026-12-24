#!/usr/bin/env python3
"""Read APRA's Australian RSE, licensee and MySuper product register."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

ROOT = "https://www.apra.gov.au"
SOURCE = ROOT + "/registers/list-superannuation-institutions"
OWNER = "Australian Prudential Regulation Authority"
LICENCE = "CC BY 4.0 with APRA exclusions"
NOTICE = ("APRA register only. No SMSFs. Funds merging, closing or transferring may remain listed. "
          "Missing products are unknown. MySuper product identifiers do not verify a payment USI. "
          "No conclusion about accepting contributions or current availability.")
HEADERS = {
    "List of RSE": ["Fund ABN", "Registration Number", "Fund Name", "Fund Type", "Fund Status",
                    "Register Address", "Postal Address", "Contact Person", "Contact Telephone Number",
                    "Contact Facsimile Number", "Trustee ABN", "Trustee Name", "Licence Number", "Class of Licence"],
    "List of Licensee": ["Trustee ABN", "Licence Number", "Trustee Name", "Postal Address", "Class of Licence"],
    "MySuper Products": ["Trustee Name", "Trustee ABN", "Fund Name", "Fund ABN", "Registration Number",
                         "Fund Type", "Current MySuper Product Name", "Product Unique Identifier",
                         "MySuper Product Type", "Employer Name", "Employer ABN"],
}
OPTS = dict(allowed_hosts={"www.apra.gov.au"}, timeout=20, max_bytes=2_000_000)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--abn", help="fund ABN, 11 digits")
    group.add_argument("--registration", help="R followed by seven digits")
    group.add_argument("--name", help="part of fund name")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 10000:
        raise Invalid("Use limit 1–50 and offset 0–9999")
    if args.abn is not None:
        args.abn = args.abn.replace(" ", "")
        if not re.fullmatch("[0-9]{11}", args.abn):
            raise Invalid("Use an 11-digit fund ABN")
    elif args.registration is not None:
        args.registration = args.registration.strip().upper()
        if not re.fullmatch("R[0-9]{7}", args.registration):
            raise Invalid("Use R followed by seven digits")
    else:
        args.name = plain(args.name)
        if not 2 <= len(args.name) <= 160:
            raise Invalid("Use a fund name fragment of 2–160 characters")
    return args


def discover(page, today):
    label, = re.findall(r"<strong>Updated: ([0-9]{1,2} [A-Za-z]+ [0-9]{4})</strong>", page)
    stamp = datetime.strptime(label, "%d %B %Y").date()
    path, = re.findall(r'href="(/system/files/[0-9]{4}-[0-9]{2}/[A-Za-z0-9%_-]+\.xlsx)"', page)
    if ("</html>" not in page or "MySuper" not in path or not path.endswith(label.replace(" ", "%20") + ".xlsx")
            or (today - stamp).days < -1):
        raise ValueError("Incomplete, conflicting or future APRA register date")
    empty_page.no_next_page(page)
    return ROOT + path, stamp


def sheet(book, i, strings, headers):
    table = ET.fromstring(book.read(f"xl/worksheets/sheet{i}.xml"))
    rows = table.findall("./{*}sheetData/{*}row")
    columns = "ABCDEFGHIJKLMN"[:len(headers)]
    if len(rows) < 2 or table.find("{*}dimension").attrib["ref"] != f"A1:{columns[-1]}{len(rows)}":
        raise ValueError("Empty or incomplete register sheet")
    for n, row in enumerate(rows, 1):
        if row.get("r") != str(n):
            raise ValueError("Unexpected row number")
        values = {}
        for cell in row.findall("{*}c"):
            ref = cell.attrib["r"]
            if ref[0] not in columns or ref[1:] != str(n) or ref[0] in values or cell.find("{*}f") is not None:
                raise ValueError("Unexpected or repeated cell")
            raw = cell.findtext("{*}v")
            if cell.get("t") == "s" and raw and raw.isdigit():
                raw = strings[int(raw)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected register cell type")
            values[ref[0]] = raw.strip() if raw else None
        if n == 1:
            if [values.get(col) for col in columns] != headers:
                raise ValueError("APRA headings changed")
        else:
            required = ("ABCDEKLMN", "ABCE", "ABCDEFGHI")[i - 1]
            if any(not values.get(col) or "\ufffd" in values[col] for col in required):
                raise ValueError("Missing or unusable register fields")
            yield n, values


def records(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(p.file_size for p in book.infolist()) > 10_000_000):
            raise ValueError("Duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        if [s.get("name") for s in workbook.findall(".//{*}sheet")] != list(HEADERS):
            raise ValueError("Changed register sheets")
        strings = ["".join(t.itertext()) for t in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        funds, trustees, products = [list(sheet(book, i, strings, h)) for i, h in enumerate(HEADERS.values(), 1)]

    licences = {}
    for n, t in trustees:
        if t["B"] in licences:
            raise ValueError("Repeated licence number")
        licences[t["B"]] = (n, t["A"], t["C"], t["E"])
    rows, abns = {}, set()
    for n, f in funds:
        trustee_row, abn, name, category = licences[f["M"]]
        if ((abn, name, category) != (f["K"], f["L"], f["N"])
                or not re.fullmatch("L[0-9]{7}", f["M"]) or not re.fullmatch("R[0-9]{7}", f["B"])
                or not all(re.fullmatch("[0-9]{11}", k) for k in (f["A"], abn))
                or f["B"] in rows or f["A"] in abns):
            raise ValueError("Duplicate fund, invalid identifier or inconsistent trustee")
        abns.add(f["A"])
        rows[f["B"]] = dict(fund_abn=f["A"], registration=f["B"], fund_name=f["C"], fund_type=f["D"],
                            fund_status=f["E"], trustee_abn=abn, trustee_name=name, licence=f["M"],
                            licence_class=category, fund_row=n, licensee_row=trustee_row, mysuper_products=[])
    ids = set()
    for n, p in products:
        row = rows[p["E"]]
        keys = ("trustee_name", "trustee_abn", "fund_name", "fund_abn", "fund_type")
        if ([row[k] for k in keys] != [p[col] for col in "ABCDF"]
                or not re.fullmatch("[0-9]{14}", p["H"]) or p["H"] in ids):
            raise ValueError("Unverified MySuper product link or identifier")
        ids.add(p["H"])
        row["mysuper_products"].append(dict(name=p["G"], product_unique_identifier=p["H"],
                                             product_type=p["I"], product_row=n))
    return list(rows.values()), len(licences), len(ids)


def run(argv):
    url = SOURCE
    try:
        args = parse(argv)
        page = nzfetch.fetch_text(url, **OPTS, same_page=True)
        today = datetime.now(timezone.utc).date()
        url, updated = discover(page, today)
        rows, licences, products = records(nzfetch.fetch_bytes(url, **OPTS, same_page=True)[0])
        hits = [r for r in rows if (not args.name or args.name in plain(r["fund_name"]))
                and (not args.abn or r["fund_abn"] == args.abn)
                and (not args.registration or r["registration"] == args.registration)]
        selected = hits[args.offset:args.offset + args.limit]
        if not selected:
            raise Invalid("No matching fund at this offset. Registration unknown.")
        end = args.offset + len(selected)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(source_page=SOURCE, source_funds=len(rows), source_licensees=licences, source_products=products,
                    total=len(hits), returned=len(selected), offset=args.offset, next_offset=end if end < len(hits) else None,
                    paging_finished=end == len(hits), note=NOTICE)
        if (today - updated).days > 35:
            meta["note"] += " Register over 35 days old. Current status unknown."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, TypeError, LookupError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify APRA register: {exc}", provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(OWNER, LICENCE, m["source_url"])
        print("Updated {latest_data} | retrieved {retrieved_at} | {returned} of {total} | next offset {next_offset}".format(**m))
        print(m["note"])
        for row in result["results"]:
            print("{registration} | {fund_name} | ABN {fund_abn} | {fund_type} | {fund_status}".format(**row))
            print("Trustee {trustee_name} | ABN {trustee_abn} | {licence} | {licence_class}".format(**row))
            print("MySuper rows", len(row["mysuper_products"]))
            for p in row["mysuper_products"]:
                print("{name} | {product_unique_identifier} | {product_type}".format(**p))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
