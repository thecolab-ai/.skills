#!/usr/bin/env python3
"""Read APRA's annual MySuper net returns and fees for the AUD 50,000 example."""
import argparse
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.apra.gov.au"
PAGE = "https://www.apra.gov.au/cppp-product-performance"
OWNER = "Australian Prudential Regulation Authority"
TERMS = "© Australian Prudential Regulation Authority. CC BY 4.0 with exceptions https://www.apra.gov.au/copyright"
RETURNS = {"AH": 3, "AD": 5, "Z": 7, "V": 10}
COLUMNS = {
    "A": "Sort ID", "B": "RSE licensee", "C": "RSE name", "D": "Public offer status",
    "E": "MySuper product name", "F": "MySuper product type", "G": "Single strategy / Lifecycle indicator",
    "H": "Lifecycle stage name", "AK": "Administration fees and costs charged ($50,000 account balance)",
    "AP": "Total fees and costs charged ($50,000 account balance)",
    **{k: f"{y} year Net Return ($50,000 rep member) p.a." for k, y in RETURNS.items()},
}
SCOPE = ("Historical net returns for a representative member. Fees are percentages of a standard balance. "
         "Total includes administration and excludes member activity fees. Blank values are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    links = re.findall(r'<a href="(/system/files/\d{4}-\d{2}/(20\d\d)%20CPPP%20-%20MySuper(?:_\d+)?\.xlsx)"'
                       r'[^>]*>(.*?)</a>', page, re.S)
    if len(links) != 1 or "</html>" not in page:
        raise ValueError("Missing or ambiguous annual MySuper download")
    path, year, tile = links[0]
    if f">{year} CPPP - MySuper</span>" not in tile:
        raise ValueError("Unexpected MySuper download label")
    stamp, = re.findall(r"<span>(\d+ [A-Za-z]+ \d{4})</span>", tile)
    published = datetime.strptime(stamp, "%d %B %Y").date()
    if not date(int(year), 6, 30) <= published <= today or published.year != int(year):
        raise ValueError("Inconsistent APRA publication date")
    return "https://" + HOST + path, published


def sheet(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        xml = read("xl/worksheets/sheet8.xml")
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
            if col not in COLUMNS and not (index == 3 and col in ("S", "AI")):
                continue
            value = cell.findtext("{*}v")
            if value is None:
                if cell.get("t", "n") != "n" or len(cell):
                    raise ValueError("Unexpected blank cell")
                continue
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())
        rows[index] = fields
    return rows


def percent(value, fee=False):
    if value is None and not fee:
        return None
    n = float(value)
    if not (0 if fee else -1) <= n <= 1 or not math.isclose(n * 10000, round(n * 10000), abs_tol=1e-8):
        raise ValueError("Unexpected fee or return precision or unit")
    return f"{100 * n:.2f}"


def parse(raw, year):
    rows = sheet(raw)
    label = f"30 June {year}"
    if (rows[2]["A"] != "Comprehensive Product Performance Package - MySuper Products " + label
            or rows[3]["S"] != f"Investment Returns (as at {label})"
            or rows[3]["AI"] != f"Fees and Costs (as at {label})" or rows[4] != COLUMNS):
        raise ValueError("Changed MySuper sheet, reference date or columns")
    stop, = [i for i, row in rows.items() if row.get("A", "").startswith("* If a product has")]
    footnote = rows[stop + 2]["A"]
    if not footnote.startswith("† The net investment returns") or "gross of tax" not in footnote:
        raise ValueError("Missing return caveat")
    products, stages, seen = set(), set(), set()
    results = []
    for i in range(5, stop):
        row = rows[i]
        if (not math.isclose(float(row["A"]), 1 + (i - 4) / 1000)
                or not all(row[c] for c in "BCDEFG") or row["G"] not in ("Single strategy", "Lifecycle")):
            raise ValueError("Missing or changed MySuper entry")
        product = tuple(row[c] for c in "BCDEFG")
        stage = row["H"]
        key = product, stage
        if key in seen or (stage and (row["G"] != "Lifecycle" or product not in products)):
            raise ValueError("Duplicate entry or unmatched lifecycle stage")
        seen.add(key)
        if stage:
            stages.add(product)
        else:
            products.add(product)
            if row["G"] == "Lifecycle":
                if any(row.get(c) for c in [*RETURNS, "AK", "AP"]):
                    raise ValueError("Unexpected lifecycle summary measures")
                continue
        returns = {str(y): percent(row.get(col)) for col, y in RETURNS.items()}
        if not any(returns.values()) or float(row["AK"]) > float(row["AP"]):
            raise ValueError("Missing returns or inconsistent fees")
        results.append(dict(fund=row["C"], licensee=row["B"], offer=row["D"], product=row["E"],
                            category=row["F"], strategy=row["G"], stage=stage or None,
                            net_return_percent_pa=returns, administration_percent=percent(row["AK"], True),
                            total_fees_and_costs_percent=percent(row["AP"], True),
                            note=footnote if "†" in row["E"] else None))
    if not results or stages != {p for p in products if p[-1] == "Lifecycle"}:
        raise ValueError("Incomplete MySuper products or stages")
    return results, len(products)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="substring of the fund, product or lifecycle stage")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = PAGE
    try:
        query = " ".join(parser.parse_args(argv).name.casefold().split())
        if not query:
            raise InputError("Supply a fund, product or stage name")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
        url, published = release(page, today)
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        rows, products = parse(raw, published.year)
        matches = [r for r in rows if any(query in (r[k] or "").casefold() for k in ("fund", "product", "stage"))]
        if not matches:
            raise InputError("No matching fund, product or stage in this annual edition")
        meta = provenance(url, OWNER, licence=TERMS, latest_data=f"{published.year}-06-30")
        meta.update(publication_url=PAGE, published=published.isoformat(), balance_aud=50000, products=products,
                    total=len(rows), returned=len(matches), complete_workbook=True, scope=SCOPE,
                    older_than_400_days=(today - published).days > 400)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify APRA workbook: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("APRA MySuper | as at {latest_data} | published {published} | AUD {balance_aud}".format(**meta))
        print("{returned} of {total} rows across {products} products | {scope}".format(**meta))
        if meta["older_than_400_days"]:
            print("Publication older than 400 days. Current figures unknown.")
        for row in data["results"]:
            print("{fund} | {product} | {offer} | {strategy}".format(**row), row["stage"] or "")
            print("  Net return % p.a. |", " | ".join(f"{y} yr {v or 'unknown'}"
                                                       for y, v in row["net_return_percent_pa"].items()))
            print("  Fees and costs | administration {administration_percent}% | total "
                  "{total_fees_and_costs_percent}%".format(**row))
            if row["note"]:
                print(row["note"])
        print("{source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
