#!/usr/bin/env python3
"""Read monthly and annual food CPI percentage changes from ABS Table 3."""
import argparse
from datetime import date, datetime
from io import BytesIO
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.abs.gov.au"
PATH = "/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/"
LATEST = "https://" + HOST + PATH + "latest-release"
OWNER = "Australian Bureau of Statistics"
LICENCE = "© Commonwealth of Australia, CC BY 4.0 unless excepted"
TITLE = "TABLE 3. CPI: Group, Sub-group and Expenditure Class, Weighted Average of Eight Capital Cities"
ANNUAL = "Percentage Change from Corresponding Month of Previous Year"
MONTHLY = "Percentage Change from Previous Period"
FIRST = "Food and non-alcoholic beverages"
END = "Alcohol and tobacco"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def release(page, today):
    period = re.findall(r'<meta name="dcterms.temporal" content="([A-Za-z]+ \d{4})"', page)
    issued = re.findall(r'>Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    upcoming = re.search(r'Next Release ([\d/]+)<br>', page)
    if len(period) != 1 or len(issued) != 1 or not upcoming or "</html>" not in page:
        raise ValueError("Missing or ambiguous release metadata")
    month = datetime.strptime(period[0], "%B %Y").date()
    published = datetime.strptime(issued[0], "%d/%m/%Y").date()
    next_date = datetime.strptime(upcoming[1], "%d/%m/%Y").date()
    if not month < published <= today <= next_date or (today - month).days > 90:
        raise ValueError("Stale or future ABS release")
    link = PATH + month.strftime("%b-%Y").lower() + "/640103.xlsx"
    if page.count(f'href="{link}"') != 1 or f'aria-label="Download - {TITLE}' not in page:
        raise ValueError("Missing expected Table 3 for this month")
    return "https://" + HOST + link, month, published, next_date


def worksheet(archive, strings, number):
    xml = ET.fromstring(archive.read(f"xl/worksheets/sheet{number}.xml"))
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Repeated row")
        fields = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            match = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not match or match[1] in fields:
                raise ValueError("Invalid cell reference")
            if cell.get("t") == "s":
                if not raw.isdigit():
                    raise ValueError("Invalid text reference")
                raw = strings[int(raw)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[match[1]] = raw
        rows[index] = fields
    return rows


def series(rows, measure, serial):
    last = rows[max(rows)]
    if last["A"] != serial:
        raise ValueError("Workbook and release periods differ")
    data = {}
    inside = False
    for col, header in rows[1].items():
        parts = [x.strip() for x in header.split(";")]
        if parts[0] != measure:
            continue
        if len(parts) != 4 or parts[2:] != ["Australia", ""]:
            raise ValueError("Unexpected series heading or geography")
        category = parts[1]
        if category == END and inside:
            if len(data) != 33:
                raise ValueError("Food group coverage changed")
            return data
        if category == FIRST:
            inside = True
        if not inside:
            continue
        if not category or category in data:
            raise ValueError("Missing or duplicate food category")
        if [rows[i][col] for i in (2, 3, 4, 5, 8)] != ["Percent", "Original", "PERCENT", "Month", serial]:
            raise ValueError("Changed unit, adjustment, frequency or series end")
        amount = float(last[col])
        identifier = rows[10][col]
        if not math.isfinite(amount) or not re.fullmatch(r"A\d+[A-Z]", identifier):
            raise ValueError("Invalid percentage or series ID")
        data[category] = amount, identifier
    raise ValueError("Missing food group boundary")


def parse(raw, month):
    serial = str((month - date(1899, 12, 30)).days)
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 15_000_000:
            raise ValueError("Oversized workbook")
        strings = ["".join(el.itertext()) for el in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        annual = series(worksheet(archive, strings, 2), ANNUAL, serial)
        monthly = series(worksheet(archive, strings, 3), MONTHLY, serial)
    if annual.keys() != monthly.keys():
        raise ValueError("Monthly and annual categories differ")
    return [{"category": key, "monthly_percent": monthly[key][0], "annual_percent": annual[key][0],
             "monthly_series": monthly[key][1], "annual_series": annual[key][1]} for key in annual]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--match", help="Case-insensitive category substring (default all)")
    parser.add_argument("--json", action="store_true")
    url = LATEST
    try:
        args = parser.parse_args(argv)
        term = args.match.strip().casefold() if args.match is not None else ""
        if args.match is not None and not term:
            raise InvalidInput("Enter a category fragment or omit --match")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=10, max_bytes=2_000_000)
        url, month, published, next_date = release(page, today)
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=10, max_bytes=3_000_000)
        rows = parse(raw, month)
        selected = [row for row in rows if term in row["category"].casefold()]
        if not selected:
            raise InvalidInput("No matching ABS food category. Omit --match for the full list.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=month.strftime("%Y-%m"))
        meta.update(release_url=LATEST, released=published.isoformat(), next_release=next_date.isoformat(),
                    geography="Weighted average of eight Australian capital cities", adjustment="Original",
                    total=len(rows), returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data required"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, ET.ParseError, zipfile.BadZipFile, RuntimeError) as exc:
        code, message = 6, f"Cannot verify ABS food series: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"ABS food CPI • {info['latest_data']} • {info['geography']} • {info['adjustment']}")
        print(f"{info['returned']} of {info['total']} categories • percentage change")
        for r in data["results"]:
            print(f"{r['category']}: {r['monthly_percent']}% monthly, {r['annual_percent']}% annual")
        print(f"{info['source_url']} • released {info['released']} • retrieved {info['retrieved_at']}")
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
