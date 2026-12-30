#!/usr/bin/env python3
"""Read NSW quarterly LGA medians and source count markers."""
import html
import unicodedata
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "dcj.nsw.gov.au"
PAGE = "https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/housing-rent-and-sales/rent-and-sales-report.html"
OWNER = "NSW Department of Communities and Justice"
LICENCE = "CC BY 4.0 with exceptions"
PATH = "/documents/about-us/families-and-communities-statistics/housing-and-rent-sales/"
PREFIX = "/content/dam/dcj/dcj-website"
REGIONS = ["Greater Metropolitan Region (GMR)", "Greater Sydney", "Rings", "Local Government Area (LGA)"]
HEADERS = {
    "rent": REGIONS + ["Dwelling Types", "Number of Bedrooms", "First Quartile Weekly Rent for New Bonds\n$",
                       "Median Weekly Rent for New Bonds\n$", "Third Quartile Weekly Rent for New Bonds\n$",
                       "New Bonds Lodged\nNo."],
    "sales": REGIONS + ["DwellingType", "First Quartile Sales Price\n$'000s", "Median Sales Price\n$'000s",
                        "Third Quartile Sales Price\n'000s", "Mean Sales Price\n$'000s", "Sales\nNo."],
}
EXTRA = {
    "rent": ["Total Bonds Held\nNo.", "Quarterly change in Median Weekly Rent",
             "Annual change in Median Weekly Rent", "Quarterly change in New Bonds Lodged",
             "Annual change in New Bonds Lodged"],
    "sales": ["Qtly change in Median", "Annual change in Median", "Qtly change in Count",
              "Annual change in Count"],
}
TYPES = {"rent": {"Total", "House", "Flat/Unit", "Townhouse", "Other"},
         "sales": {"Total", "Strata", "Non Strata"}}
BEDS = {"Total", "Bedsitter", "1 Bedroom", "2 Bedrooms", "3 Bedrooms", "4 or more Bedrooms", "Not Specified"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def release(page, kind, today):
    if re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?:\s|["'])|next(?=[\s>]))""", page, re.I):
        raise ValueError("Unexpected pagination in source page")
    if "</html>" not in page:
        raise ValueError("incomplete report page")
    stamp, = re.findall(r'Last updated: </span><time datetime="([0-9-]+)">', page)
    updated = date.fromisoformat(stamp)
    (link, month, year), = re.findall(
        rf'<a href="([^"]+\.xlsx)">{kind.title()} tables (March|June|September|December) (\d{{4}}) quarter</a>', page)
    path = PATH + f"{kind}-tables-{month.lower()}-{year}-quarter.xlsx"
    if link not in (path, PREFIX + path):
        raise ValueError("unexpected report download path")
    month_no = datetime.strptime(month, "%B").month
    end = date(int(year) + (month_no == 12), month_no % 12 + 1, 1) - timedelta(days=1)
    if not end <= updated <= today:
        raise ValueError(f"inconsistent report ending {end}")
    return "https://" + HOST + link, "https://" + HOST + path, end, stamp


def rows(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(i.file_size for i in book.infolist()) > 45_000_000):
            raise ValueError("oversized or duplicate workbook parts")
        strings = ["".join(el.itertext()).strip() for el in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = book.read("xl/worksheets/sheet2.xml")
    for _, row in ET.iterparse(io.BytesIO(sheet)):
        if not row.tag.endswith("}row"):
            continue
        i = row.attrib["r"]
        values = {}
        for cell in row.findall("{*}c"):
            col = cell.attrib["r"].removesuffix(i)
            if col not in list("ABCDEFGHIJKLMNO"):
                continue
            raw = cell.findtext("{*}v")
            if col in values or cell.get("t", "n") not in ("s", "n") or cell.find("{*}f") is not None:
                values["invalid"] = col
            elif raw is not None:
                if cell.get("t") == "s":
                    if not raw.isdecimal() or len(raw) > 9 or int(raw) >= len(strings):
                        values["invalid"] = col
                        continue
                    raw = strings[int(raw)]
                values[col] = raw
        row.clear()
        yield int(i), values


def published_count(value):
    if value in ("s", "-"):
        return value
    if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*", value) or int(value.replace(",", "")) <= 30:
        raise ValueError("invalid count")
    return int(value.replace(",", ""))


def measure(row, kind, extra):
    rent = kind == "rent"
    if "invalid" in row or row["E"] not in TYPES[kind] or (rent and row["F"] not in BEDS):
        raise ValueError("invalid cell or unknown category")
    count = published_count(row["J"])
    data = dict(lga=row["D"], dwelling_type=row["E"], count=count)
    fields = ["first_quartile", "median", "third_quartile"]
    if rent:
        data["bedrooms"] = row["F"]
    else:
        fields.append("mean")
    for key, col in zip(fields, "GHI" if rent else "FGHI"):
        raw = row[col]
        if count == "-" and raw == "-":
            data[key] = None
        elif count != "-" and raw.isdecimal() and int(raw) > 0:
            data[key] = int(raw)
        else:
            raise ValueError("invalid price or suppression marker")
    if extra:
        if rent:
            data["total_bonds_held"] = published_count(row["K"])
        keys = ("median_change_quarter", "median_change_year", "count_change_quarter", "count_change_year")
        for key, col in zip(keys, "LMNO" if rent else "KLMN"):
            value = row.get(col)
            if value not in (None, "-") and not re.fullmatch(r"-?\d*\.\d+%", value):
                raise ValueError("unexpected change format")
            data[key] = value
    return data


def parse(body, kind, end, lga, skipped=None):
    if skipped is None:
        skipped = []
    rent = kind == "rent"
    title = "Table 1. Weekly rents" if rent else "Table 3. Sale prices"
    first = end.replace(month=end.month - 2, day=1)
    period = f"Reporting period: {first:%B} to {end:%B %Y}"
    header = 9 if rent else 7
    lines = rows(body)
    intro = {}
    for i, row in lines:
        intro[i] = row
        if i >= header:
            break
    note = intro[3]["A"]
    if (intro[1]["A"] != title + " statistics by NSW Local Government Area"
            or intro[2]["A"] != period or "(s): 30 or fewer" not in note or "(-): 10 or fewer" not in note
            or [intro[header][k] for k in "ABCDEFGHIJ"] != HEADERS[kind]):
        raise ValueError("changed table, units, suppression notes or quarter")
    columns = "KLMNO" if rent else "KLMN"
    extra = any(k in intro[header] for k in columns)
    if ("invalid" in intro[header] or
            (extra and [intro[header][k] for k in columns] != EXTRA[kind])):
        raise ValueError("changed trend column headings")
    seen, areas, totals, results = {}, {}, set(), {}
    damaged = set()
    for expected, (i, row) in enumerate(lines, start=header + 1):
        if i != expected:
            raise ValueError("gap in statewide LGA block")
        region = [row[k] for k in "ABC"]
        if region == ["Total", "Total", "Inner Ring"] and row["D"] == "Total":
            break
        if region != ["Total"] * 3:
            raise ValueError("unexpected grouping in statewide block")
        name = row.get("D")
        area = plain(name)
        if name == "Total":
            if areas:
                raise ValueError("unexpected subtotal")
        elif area:
            areas.setdefault(area, name)
        if row.get("E") == "Total" and (not rent or row.get("F") == "Total"):
            totals.add(area)
        label = " / ".join(row.get(k, "?") for k in ("DEF" if rent else "DE"))
        try:
            if not area:
                raise ValueError("missing area")
            # Check identity before prices so an invalid copy cannot resolve a conflict.
            key = (area, row["E"], row["F"] if rent else None)
            if key in seen:
                if seen[key] is not None:
                    skipped.append(seen[key])
                    seen[key] = None
                    results.pop(key, None)
                raise ValueError("duplicate LGA category")
            seen[key] = None
            data = measure(row, kind, extra)
        except (ValueError, KeyError):
            damaged.add(area)
            skipped.append(f"row {i} {label}")
            continue
        seen[key] = f"row {i} {label}"
        if name == "Total":
            if lga == "nsw":
                results[key] = dict(data, lga="NSW")
        elif area == lga:
            results[key] = data
    else:
        raise ValueError("incomplete statewide block")
    if not areas.keys() & totals:
        raise ValueError("missing LGA totals")
    for area in sorted(areas.keys() - totals - damaged):
        skipped.append(f"{areas[area]} / missing Total")
    if "total" not in totals and "total" not in damaged:
        skipped.append("NSW / missing Total")
    if not results and (skipped or lga == "nsw"):
        raise ValueError("Cannot verify requested area in incomplete report")
    if not results:
        raise InvalidInput("no exact LGA label in this report")
    return list(results.values()), len(areas)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=("rent", "sales"))
    parser.add_argument("lga", help="council area label or NSW for statewide figures")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        lga = plain(args.lga)
        if lga == "new south wales":
            lga = "nsw"
        elif lga != "nsw":
            lga = re.sub(r" (?:city council|council|lga)$", "", lga.removeprefix("city of "))
            if lga == "nsw":
                raise InvalidInput("provide one NSW local government area")
        if not lga or lga == "total":
            raise InvalidInput("provide one NSW local government area")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        body, _, final = nzfetch.fetch_bytes(PAGE, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
        if final != PAGE:
            raise ValueError("Unexpected report page redirect")
        page = body.decode("utf-8")
        url, canonical, end, updated = release(page, args.series, today)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=end.isoformat())
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=6_000_000)
        if final not in (url, canonical):
            raise ValueError("unexpected download redirect")
        skipped = []
        try:
            results, total = parse(body, args.series, end, lga, skipped)
        finally:
            if skipped:
                meta.update(skipped=len(skipped), skipped_records=skipped, complete=False)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify NSW report: {exc}", meta)
    rent = args.series == "rent"
    meta.update(source_url=final, report_url=PAGE, page_updated=updated, series=args.series,
                median_units="AUD per week for new bonds" if rent else "thousands of AUD",
                count_units="new bonds lodged" if rent else "properties sold",
                markers={"s": "30 or fewer", "-": "10 or fewer, median withheld"},
                lga_count=total, returned=len(results), complete=not skipped)
    if (today - end).days > (150 if rent else 245):
        meta["warning"] = "Old report quarter. Current medians are unknown."
    return result_envelope(results, meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
