#!/usr/bin/env python3
"""Read the latest DAFF Australian meat export figures by destination area."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
SOURCE_URL = "https://www.agriculture.gov.au/export/controlled-goods/meat/statistics"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "Commonwealth of Australia. CC BY 4.0 unless otherwise stated."
PRODUCTS = {"chilled": "Chilled beef/veal", "beef": "Total beef/veal", "buffalo": "Buffalo",
            "mutton": "Mutton", "lamb": "Lamb", "goat": "Goat", "pork": "Pork",
            "fancy": "Fancy meats", "total": "Total"}
AREAS = {"European Union (EU)", "Other western Europe", "Eastern Europe", "USA East Coast",
         "USA West Coast", "Canada East Coast", "Canada West Coast", "Japan", "Korea", "Taiwan",
         "Other Asia", "Middle East", "Other destinations", "Total Aus"}
NOTE = ("Monthly snapshot, potentially incomplete. Chilled beef/veal is included in total beef/veal. "
        "Total Aus covers all areas. Published totals can differ from sums of displayed weights.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_date():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def cells(row, tag):
    if row.tag != "tr" or any(c.tag != tag for c in row):
        raise ValueError("Unexpected export table row")
    return [" ".join("".join(c.itertext()).split()) for c in row]


def parse(page, today):
    title = r"<h2>Latest red meat export figures for ([A-Za-z]+) \(updated as of (\d{1,2} [A-Za-z]+ \d{4})\)</h2>"
    tables = re.findall(title + r"\s*(<table\b.*?</table>)", page, re.S)
    if len(tables) != 1 or page.count("Latest red meat export figures for ") != 1:
        raise ValueError("Missing or repeated export snapshot")
    month, stamp, body = tables[0]
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if day > today or month != day.strftime("%B"):
        raise ValueError("Future date or uncertain reporting month")
    try:
        table = ET.fromstring(body)
    except ET.ParseError as exc:
        raise ValueError("Malformed export table") from exc
    if ([node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1
            or cells(table[0][0], "th") != ["Area"] + [f"{label} (kg)" for label in PRODUCTS.values()]):
        raise ValueError("Export columns or units changed")
    rows = {}
    for tr in table[1]:
        fields = cells(tr, "td")
        if len(fields) != 1 + len(PRODUCTS) or fields[0] in rows:
            raise ValueError("Incomplete or repeated area row")
        if not all(re.fullmatch(r"[0-9]{1,12}", value) for value in fields[1:]):
            raise ValueError("Missing or invalid weight")
        weights = dict(zip(PRODUCTS, map(int, fields[1:])))
        # Published whole kg do not reconcile exactly. Bound differences to one kg per component.
        subtotal = sum(v for k, v in weights.items() if k not in ("chilled", "total"))
        if weights["chilled"] > weights["beef"] or abs(subtotal - weights["total"]) > len(PRODUCTS) - 2:
            raise ValueError("Inconsistent product weights")
        rows[fields[0]] = weights
    if set(rows) != AREAS:
        raise ValueError("Incomplete or changed destination grouping")
    for product, total in rows["Total Aus"].items():
        regional = sum(w[product] for a, w in rows.items() if a != "Total Aus")
        if abs(total - regional) > len(rows) - 1:
            raise ValueError("Area weights disagree materially with Total Aus")
    return day, rows


def lookup(area=None, product=None):
    if area is not None and not area.strip():
        raise InputError("Supply a non-empty area")
    term = (area or "").strip().casefold()
    if not any(term in name.casefold() for name in AREAS):
        raise InputError("No matching destination area. Omit --area to see the published groups.")
    page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.agriculture.gov.au"}, timeout=15, max_bytes=1_000_000)
    today = local_date()
    day, rows = parse(page, today)
    columns = {product: PRODUCTS[product]} if product else PRODUCTS
    results = [dict(area=name, kg={p: weights[p] for p in columns})
               for name, weights in rows.items() if term in name.casefold()]
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=day.isoformat())
    meta.update(month=day.strftime("%Y-%m"), over_14_days_old=(today - day).days > 14,
                products=columns, total_rows=len(rows), returned=len(results), paging_complete=True, note=NOTE)
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    flag = " (over 14 days old)" if meta["over_14_days_old"] else ""
    print(f"{PUBLISHER} | {meta['month']} updated {meta['latest_data']}{flag}")
    print(f"{SOURCE_URL} | retrieved {meta['retrieved_at']} | {meta['returned']}/{meta['total_rows']} rows")
    print(NOTE)
    for row in data["results"]:
        print(row["area"] + " | " + " | ".join(f"{PRODUCTS[p]} {v:,} kg" for p, v in row["kg"].items()))
    print(LICENCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="substring of a destination area or Total Aus")
    parser.add_argument("--product", choices=PRODUCTS, type=str.lower)
    parser.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.area, args.product)
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Meat exports: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
