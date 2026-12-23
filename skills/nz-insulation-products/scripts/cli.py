#!/usr/bin/env python3
"""Read one section of EECA's List of Accepted Insulation Products."""
import argparse
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Energy Efficiency and Conservation Authority (EECA)"
SITE = "https://www.eeca.govt.nz"
HOME = SITE + "/co-funding-and-support/products/warmer-kiwi-homes-programme/"
PAGE = HOME + "products-approved-for-funding/"
HOSTS = {"www.eeca.govt.nz"}
SHEETS = ["Instructions", "Ceiling", "Underfloor", "Wall"]
COLUMNS = ["manufacturer_importer", "brand", "product_type", "material", "r_value", "gms_name"]
NOTE = ("Saved worksheet flags only. Current validity unknown. Listing does not establish funding, "
        "suitability or compliance. Check programme exclusions, including for wall insulation.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def discover(source):
    sections = re.findall(r"<h3>Approved products lists for Warmer Kiwi Homes</h3>(.*?)<h3>", source, re.S)
    if len(sections) != 1 or "</html>" not in source:
        raise ValueError("Missing or incomplete Warmer Kiwi Homes section.")
    links = re.findall(r'href="([^"]+)">Approved insulation products\b', sections[0])
    if len(links) != 1:
        raise ValueError("Expected one insulation workbook.")
    match = re.fullmatch(r"/assets/EECA-Resources/Product-regulations/List-of-accepted-insulation-products-"
                         r"(\d{1,2}-[a-zA-Z]+-\d{4})\.xlsx", links[0])
    if not match:
        raise ValueError("Unrecognised EECA workbook link or file date.")
    date = datetime.strptime(match[1], "%d-%B-%Y").date()
    if date > nztime.now().date():
        raise ValueError("Unexpected future workbook date.")
    return SITE + links[0], date


def xml(book, name):
    data = book.read("xl/" + name + ".xml")
    if b"<!DOCTYPE" in data:
        raise ValueError("Unexpected XML document type.")
    return ET.fromstring(data)


def cells(sheet, strings):
    data = {}
    for row in sheet.findall("{*}sheetData/{*}row"):
        number = int(row.attrib["r"])
        record = {}
        for cell in row.findall("{*}c"):
            value = cell.findtext("{*}v")
            if value is None and not len(cell):
                continue
            ref = cell.attrib["r"]
            if not value or not re.fullmatch(f"[A-I]{number}", ref) or ref[0] in record:
                raise ValueError(f"Unknown, missing or repeated cell {ref}.")
            kind = cell.get("t", "n")
            if kind == "s" and value.isdigit():
                value = strings[int(value)]
            elif kind not in {"str", "n"}:
                raise ValueError(f"Unexpected cell type at {ref}.")
            record[ref[0]] = " ".join(value.split())
        if record:
            if number in data or row.get("hidden", "0") != "0":
                raise ValueError("Repeated or hidden data row.")
            data[number] = record
    return data


def products(rows, section):
    if rows[1] != {"A": "List of accepted insulation products: " + section.upper() + " INSULATION"}:
        raise ValueError("Wrong worksheet title.")
    headers = rows[3]
    if [headers[k].lower() for k in "ABCDEF"] != [
            "manufacturer / importer", "brand name", "prod. type", "material type", "r-value", "gms name"]:
        raise ValueError("Changed product headers.")
    zones, comment = ("GH", "I") if section == "ceiling" else ("G", "H")
    if (set(headers) != set("ABCDEF" + zones + comment) or headers[comment] != "Comments"
            or any(not re.fullmatch(r"Climate Zones .+\([mM]inimum R[0-9.]+\)", headers[k]) for k in zones)
            or len({headers[k] for k in zones}) != len(zones)):
        raise ValueError("Changed climate zone or comment columns.")
    end = max(rows)
    if (end < 6 or set(rows) != {1, *range(3, end + 1)} or rows[end - 1] != {"A": "Notes:"}
            or set(rows[end]) != {"A", "B"} or rows[end]["A"] != "'Lower Spec'" or not rows[end]["B"]):
        raise ValueError("Incomplete product list or missing Lower Spec note.")
    results = []
    for i in range(4, end - 1):
        row = rows[i]
        if (not set(row) <= set(headers) or not all(row.get(k) for k in "ABCDEF" + zones)
                or any(row[k] not in {"Yes", "No", "Lower Spec"} for k in zones)):
            raise ValueError(f"Missing field or unknown flag on row {i}.")
        item = dict(zip(COLUMNS, [row[k] for k in "ABCDEF"]))
        value = float(item["r_value"])
        if not (0 < value and abs(round(value, 3) - value) < 1e-10):
            raise ValueError("Unexpected R-value.")
        item.update(r_value=round(value, 3), row=i, zone_flags={headers[k]: row[k] for k in zones},
                    comments=row.get(comment))
        results.append(item)
    return results, rows[end]["B"]


def parse(body, section, date):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if sum(f.file_size for f in book.infolist()) > 4_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Unexpected workbook size or duplicate files.")
        sheets = xml(book, "workbook").findall("{*}sheets/{*}sheet")
        if [s.attrib["name"] for s in sheets] != SHEETS or any(s.get("state", "visible") != "visible" for s in sheets):
            raise ValueError("Unexpected workbook sections.")
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in xml(book, "sharedStrings").findall("{*}si")]
        title = cells(xml(book, "worksheets/sheet1"), strings)[1]["A"]
        period = datetime.strptime(title, "EECA's List of Accepted Insulation Products from %B %Y").date()
        if period > date:
            raise ValueError("List period later than file date.")
        index = SHEETS.index(section.title()) + 1
        rows = cells(xml(book, f"worksheets/sheet{index}"), strings)
        items, note = products(rows, section)
        return items, note, period.strftime("%Y-%m")


def run(argv):
    url = PAGE
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("section", choices=[s.lower() for s in SHEETS[1:]])
        parser.add_argument("--search")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        query = (args.search or "").strip().casefold()
        if args.search is not None and not any(c.isalnum() for c in query):
            raise Invalid("Supply a brand, manufacturer, product or material.")
        url, date = discover(nzfetch.fetch_text(PAGE, allowed_hosts=HOSTS, max_bytes=1_000_000, timeout=15))
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, max_bytes=1_000_000, timeout=15)
        if url != final:
            raise ValueError("Unexpected workbook redirect.")
        items, note, period = parse(body, args.section, date)
        rows = [item for item in items if any(query in item[k].casefold() for k in COLUMNS if k != "r_value")]
        if not rows:
            raise Invalid("No matching product in the selected worksheet.")
        meta = provenance(url, OWNER, latest_data=period)
        meta.update(index_url=PAGE, filename_date=date.isoformat(), worksheet=args.section.title(),
                    worksheet_rows=len(items), total=len(rows), returned=len(rows), paging_complete=True,
                    lower_spec=note, note=NOTE, programme_url=HOME + "information/")
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, RuntimeError, ET.ParseError,
            zlib.error, zipfile.BadZipFile, OSError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify EECA workbook: {exc}", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['worksheet']} | from {meta['latest_data']} | {meta['returned']} of {meta['worksheet_rows']} rows")
        print(meta["note"])
        print("Lower Spec:", meta["lower_spec"])
        for row in out["results"]:
            print(" | ".join(str(row[k]) for k in COLUMNS), row["zone_flags"], row["comments"] or "")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
