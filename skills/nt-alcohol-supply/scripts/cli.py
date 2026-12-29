#!/usr/bin/env python3
"""Read regional wholesale pure alcohol supply from Northern Territory quarterly workbooks."""
import html
import unicodedata
import argparse
import time
from datetime import date, datetime, timedelta, timezone
import io
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.nt.gov.au"
BASE = "https://data.nt.gov.au/dataset/wholesale-alcohol-supply-by-quarter-"
OWNER = "Northern Territory Government"
LICENCE = "Creative Commons Attribution"
REGIONS = ("Alice Springs", "Darwin", "Katherine", "Nhulunbuy", "NT Balance", "Palmerston", "Tennant Creek")
PRODUCTS = ("Cask Wine", "Bottled Wine", "Fortified Wine", "Cider", "Standard Spirits",
            "Mixed Spirits", "Full-Strength Beer", "Mid-Strength Beer", "Low-Strength Beer")
HEADERS = ["Region", "Quarter Ending", *(p + " PAC" for p in PRODUCTS), "Total PAC"]
NOTICE = ("NT licensed wholesalers to NT licensed retailers only. Negative values represent returns. "
          "Other sources and consumption are outside scope. Figures may be revised.")
ACST = timezone(timedelta(hours=9, minutes=30))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def download(url, year, today):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    if (f"Wholesale Alcohol Supply by Quarter, {year}" not in page or LICENCE not in page
            or "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected dataset page or licence")
    label, = re.findall(r'Last Updated</th>\s*<td class="dataset-details">\s*([^<]+)</td>', page)
    updated = datetime.strptime(label.strip(), "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future dataset update")
    link, = re.findall(r'href="(https://data\.nt\.gov\.au/dataset/[a-f0-9-]+/resource/[a-f0-9-]+/download/[a-z0-9.-]+\.xlsx)"', page)
    time.sleep(10)  # Portal crawl delay
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if final != link:
        raise ValueError("Unexpected workbook redirect")
    return raw, link, updated


def sheet(book, number, shared):
    xml = ET.fromstring(book.read(f"xl/worksheets/sheet{number}.xml"))
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = row.attrib["r"]
        if not index.isdecimal() or index in rows:
            raise ValueError("Bad worksheet row reference")
        values = {}
        for cell in row.findall("{*}c"):
            ref = cell.attrib["r"]
            if not re.fullmatch("[A-Z]" + index, ref) or ref[0] in values:
                raise ValueError("Bad worksheet column reference")
            val = cell.findtext("{*}v")
            if not val:
                continue
            kind = cell.get("t", "n")
            if kind == "s" and val.isdecimal():
                # Treat an invalid string reference like any other unreadable cell.
                try:
                    val = shared[int(val)]
                except (ValueError, IndexError):
                    val = ""
            elif kind not in ("n", "str"):
                val = ""
            values[ref[0]] = val.strip()
        rows[index] = values
    return rows


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if sum(i.file_size for i in book.infolist()) > 5_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Oversize or duplicate workbook parts")
        doc = ET.fromstring(book.read("xl/workbook.xml"))
        names = [s.get("name") for s in doc.findall("{*}sheets/{*}sheet")]
        props = doc.find("{*}workbookPr")
        if names != ["Data", "Notes"] or (props is not None and props.get("date1904", "0") != "0"):
            raise ValueError("Changed sheets or date system")
        shared = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        return sheet(book, 1, shared), sheet(book, 2, shared)


def pac_fractions(notes):
    """Note 6 uses A/B in older releases and B/C in newer ones."""
    products = {plain(p): p for p in PRODUCTS}
    factors = dict.fromkeys(PRODUCTS)
    seen = set()
    columns = None
    for row in notes.values():
        for label, amount in (("A", "B"), ("B", "C")):
            if re.fullmatch(r"6\. The following (?:percentages|factors) were used to calculate "
                            r"pure alcohol content from beverage volume:", row.get(label, "")):
                columns = label, amount
        if not columns:
            continue
        label, amount = columns
        if re.match(r"(?!6\.)\d+\.\s", row.get(label, "")):
            break
        product = products.get(plain(row.get(label)))
        if not product:
            continue
        raw = row.get(amount, "")
        value = float(raw) if re.fullmatch(r"[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", raw) else None
        if product in seen or value is None or not 0 < value <= 1:
            factors[product] = None
        else:
            factors[product] = value
        seen.add(product)
    return factors


def parse(raw, year, updated):
    try:
        rows, notes = workbook(raw)
    except (zlib.error, zipfile.BadZipFile, EOFError) as exc:
        raise ValueError("Damaged or incomplete XLSX archive") from exc
    if rows.pop("1") != dict(zip("ABCDEFGHIJKL", HEADERS)):
        raise ValueError("Changed product or unit headings")
    text = " ".join(v for row in notes.values() for v in row.values())
    (start, end), = re.findall(r"litres of pure alcohol content \(PAC\) to retailers from ([\d/]+) to ([\d/]+)", text)
    start, end = (datetime.strptime(d, "%d/%m/%Y").date() for d in (start, end))
    ends = [date(year, m, d) for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    if start != date(year, 1, 1) or end not in ends or end > updated:
        raise ValueError("Unverified reporting period")
    published = ends[:ends.index(end) + 1]
    expected = {(name, d) for name in REGIONS for d in published}
    results, skipped, seen, unidentified = {}, [], set(), []
    for number, cells in rows.items():
        if not cells:
            continue
        try:
            region = cells["A"]
            stamp = date(1899, 12, 30) + timedelta(days=int(cells["B"]))
            if (region, stamp) not in expected:
                raise ValueError("Unexpected region or period")
        except (ValueError, KeyError, OverflowError):
            unidentified.append(f"row {number}: unverified region or quarter")
            continue
        key = region, stamp
        if key in seen:
            if key in results:
                del results[key]
                skipped.append(f"{region} {stamp}: duplicate region and quarter")
            continue
        seen.add(key)
        try:
            amounts = [float(cells[c]) for c in "CDEFGHIJKL"]
            if not all(map(math.isfinite, amounts)):
                raise ValueError("Invalid PAC")
        except (KeyError, ValueError):
            skipped.append(f"{region} {stamp} row {number}: missing or invalid volume")
            continue
        results[key] = dict(region=region, quarter=stamp.month // 3, quarter_ending=stamp.isoformat(),
                            products_litres_pac=dict(zip(PRODUCTS, amounts)), total_litres_pac=amounts[-1],
                            sheet_row=int(number))
    skipped.extend(f"{name} {d}: missing row" for name, d in sorted(expected - seen))
    if not results:
        raise ValueError("No readable volume rows")
    return list(results.values()), skipped, unidentified, end, pac_fractions(notes)


def lookup(argv):
    ap = Parser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--year", type=int, required=True, help="calendar year from 2021")
    ap.add_argument("--quarter", type=int, choices=range(1, 5))
    ap.add_argument("--region", help="exact region name, ignoring case")
    ap.add_argument("--json", action="store_true")
    today = datetime.now(ACST).date()
    meta = provenance(BASE + "2026", OWNER, licence=LICENCE)
    try:
        args = ap.parse_args(argv)
        if not 2021 <= args.year <= today.year:
            raise Invalid(f"Choose a year from 2021 through {today.year}")
        region = plain(args.region) if args.region is not None else None
        if region is not None and region not in {plain(v) for v in REGIONS}:
            raise Invalid("Choose a region from " + ", ".join(REGIONS))
        url = BASE + str(args.year)
        meta = provenance(url, OWNER, licence=LICENCE)
        raw, link, updated = download(url, args.year, today)
        rows, skipped, unidentified, end, fractions = parse(raw, args.year, updated)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=end.isoformat())
        meta.update(workbook_url=link, dataset_updated=updated.isoformat(), year=args.year,
                    pac_fractions=fractions, unit="litres of pure alcohol content (PAC)", timezone="Australia/Darwin",
                    total=len(rows) + len(skipped), partial=bool(skipped or unidentified),
                    skipped_count=len(skipped), unidentified_rows=unidentified,
                    skipped=skipped, paging_complete=True, notice=NOTICE)
        if args.quarter and args.quarter > end.month // 3:
            raise Invalid(f"Quarter outside published coverage ending {end}")
        matches = [r for r in rows if (not region or region == plain(r["region"]))
                   and (not args.quarter or r["quarter"] == args.quarter)]
        if not matches:
            raise ValueError("No readable rows for requested region and period")
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, IndexError, KeyError, ET.ParseError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify NT quarterly workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "rows through", m["latest_data"], "updated", m["dataset_updated"])
        print(m["unit"], "·", NOTICE)
        print("Workbook PAC assumptions", ", ".join(
            f"{k} {v*100:g}%" if v is not None else f"{k} unknown"
            for k, v in m["pac_fractions"].items()))
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"], *m["unidentified_rows"])
        for row in data["results"]:
            print(row["region"], row["quarter_ending"], "total", row["total_litres_pac"])
            for label, amount in row["products_litres_pac"].items():
                print(" ", label, amount)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
