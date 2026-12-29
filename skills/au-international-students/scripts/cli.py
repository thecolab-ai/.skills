#!/usr/bin/env python3
"""Read Australian international student and course counts year to date."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.education.gov.au"
URL = "https://www.education.gov.au/international-education-data-and-research/international-student-monthly-summary-and-data-tables"
OWNER = "Australian Government Department of Education"
LICENCE = "© Commonwealth of Australia. CC BY 4.0 for covered material"
SECTORS = {"higher": "Higher Education", "vet": "VET", "schools": "Schools",
           "elicos": "ELICOS", "non-award": "Non-award", "total": "Grand Total"}
FILTERS = ("Region", "Nationality", "State", "ProviderType", "Broad Field Of Education",
           "Narrow Field Of Education", "Detailed Field Of Education", "Level Of Study",
           "Foundation", "New to Australia", "Ends This Year")
NOTE = ("PRISMS, Australia, student visas. Students are individuals. Enrolments count courses, "
        "including multiple courses per person. Commencements count new course enrolments. "
        "Only the latest national summary includes a student headcount here.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def sector_key(value):
    term = plain(value)
    for key, label in SECTORS.items():
        if term in (plain(key), plain(label)):
            return key
    return term


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def summary(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "<!--" in page or 'rel="next"' in page
            or page.count(f'<link rel="canonical" href="{URL}"') != 1):
        raise ValueError("Unexpected summary page")
    stamp, = re.findall(r'name="dcterms.date" content="scheme=dcterms.ISO8601; ([^"]+)"', page)
    published = datetime.fromisoformat(stamp).date()
    body, = re.findall(r"<h3><strong>Key points</strong></h3><ul>(.*?)</ul>", page, re.S)
    if re.search(r"<(?!/?li>)[^>]+>", body):
        raise ValueError("Unverified summary markup")
    number = r"([1-9][0-9]{0,2}(?:,[0-9]{3})+)"
    period, students = re.findall(r"<li>In the YTD ([A-Za-z]+ 20[0-9]{2}), " + number
                                  + " international students studied in Australia", body)[0]
    if body.count("international students studied in Australia") != 1:
        raise ValueError("Ambiguous student count")
    enrolments, starts = re.findall("in the YTD " + period + " there were " + number
                                    + r" international student enrolments[^<]+?The number of commencements \("
                                    + number + r"\)", body)[0]
    if body.count("international student enrolments") != 1 or body.count("number of commencements") != 1:
        raise ValueError("Ambiguous course counts")
    month = datetime.strptime(period, "%B %Y").date()
    end = (month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    if not end <= published <= today:
        raise ValueError("Invalid publication date for monthly figures")
    counts = [int(x.replace(",", "")) for x in (students, enrolments, starts)]
    if not counts[1] >= max(counts[0], counts[2]):
        raise ValueError("Inconsistent national counts")
    return end, published, counts


def workbook_url(page, end):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    links = re.findall(r'<a class="file type-xlsx" href="(/download/\d+/international-student-data-year-date-ytd/'
                       r'\d+/[a-z]+-20\d\d-latest-data/xlsx)">(.*?)</a>', page, re.S)
    suffix = end.strftime("/%B-%Y-latest-data/xlsx").lower()
    matches = [url for url, text in links if url.endswith(suffix)
               and end.strftime("(%B %Y Latest data)") in text]
    if len(matches) != 1:
        raise ValueError(f"Cannot identify a unique {end:%B %Y} Latest data workbook")
    return "https://" + HOST + matches[0]


def sheet(book, strings):
    root = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    if any(c.get("hidden") in ("1", "true")
           for c in root.findall(".//{*}cols/{*}col")):
        raise ValueError("Hidden data columns")
    rows = {}
    for row in root.findall(".//{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Repeated row")
        values = rows[index] = {}
        if row.get("hidden") in ("1", "true"):
            continue
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            ref = cell.get("r", "")
            col = ref.rstrip("0123456789")
            if (cell.find("{*}f") is not None or not col.isalpha()
                    or ref != col + str(index) or col in values):
                values["_invalid"] = "formula or misaligned cell"
                continue
            if raw is None:
                continue
            kind = cell.get("t", "n")
            if kind == "s" and raw.isascii() and raw.isdigit() and int(raw) < len(strings):
                values[col] = strings[int(raw)].strip()
            elif kind == "n" and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
                values[col] = raw
            else:
                values[col] = ""
    return rows


def column(number):
    label = ""
    while number:
        number, digit = divmod(number-1, 26)
        label = chr(65+digit) + label
    return label


def extract(data, end, year, national):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        for path in ("xl/workbook.xml", "xl/sharedStrings.xml", "xl/worksheets/sheet1.xml"):
            if book.namelist().count(path) != 1 or book.getinfo(path).file_size > 500_000:
                raise ValueError("Unexpected pivot workbook")
        first = ET.fromstring(book.read("xl/workbook.xml")).find(".//{*}sheets/{*}sheet")
        if first is None or first.get("name") != "AEI_Pivot" or first.get("state", "visible") != "visible":
            raise ValueError("Missing sector pivot")
        strings = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rows = sheet(book, strings)
    # The December pivot starts on row 1. Monthly files can have a leading blank.
    first_row = 2 if not rows.get(1) else 1
    if (rows[first_row] != {"A": "Month", "B": end.strftime("%b")} or any(
            rows[i] != {"A": name, "B": "(All)"} for i, name in enumerate(FILTERS, first_row + 1))):
        raise ValueError("Filtered or mismatched pivot")
    axis = first_row + 15
    band = rows[axis]
    width = (len(band)-1)//2
    years = list(range(end.year-width+1, end.year+1))
    headers = {"A": "Sector"}
    headers.update({column(i): str(y) for i, y in enumerate(years + years, 2)})
    if (width < 1 or width > 50 or band != headers or rows[axis - 2] != {"B": "Values", "C": "Year"}
            or rows[axis - 1] != {"B": "Sum of DATA YTD Enrolments", column(width+2): "Sum of DATA YTD Commencements"}):
        raise ValueError("Changed YTD measures or years")
    if year not in years:
        raise Invalid(f"Workbook covers {years[0]} to {end.year}")
    body = {i: r for i, r in rows.items() if i > axis}
    names = Counter(r.get("A") for r in body.values())
    results, skipped = [], []
    for i, r in body.items():
        name = r.get("A")
        if name not in SECTORS.values() or names[name] != 1:
            skipped.append(f"Row {i} ({name or 'unlabelled'}) unknown or duplicate sector")
            continue
        if "_invalid" in r:
            skipped.append(f"Row {i} ({name}) {r['_invalid']}")
            continue
        if name == "Grand Total" and national is not None:
            latest = [r.get(column(width*k+1), "") for k in (1, 2)]
            if any(val.isdecimal() and val != str(total) for val, total in zip(latest, national[1:])):
                raise ValueError("Latest totals disagree with summary")
        pos = 2 + years.index(year)
        values = [r.get(column(c), "") for c in (pos, pos+width)]
        if not all(re.fullmatch("[0-9]{1,8}", v) for v in values) or int(values[1]) > int(values[0]):
            skipped.append(name + " invalid course counts")
            continue
        results.append(dict(sector=name, enrolments=int(values[0]), commencements=int(values[1])))
    missing = [name for name in SECTORS.values() if not names[name]]
    sectors = [r for r in results if r["sector"] != "Grand Total"]
    total = next((r for r in results if r["sector"] == "Grand Total"), None)
    if total is None and national is not None and year == end.year:
        # Use the summary only for verification, never to fill a missing pivot row.
        total = dict(enrolments=national[1], commencements=national[2])
    if total is not None:
        remaining_enrolments = total["enrolments"] - sum(r["enrolments"] for r in sectors)
        remaining_starts = total["commencements"] - sum(r["commencements"] for r in sectors)
        # Missing sectors together cannot have more starts than enrolments.
        complete = len(sectors) == len(SECTORS) - 1
        if not 0 <= remaining_starts <= remaining_enrolments or (complete and remaining_enrolments != 0):
            raise ValueError("Sector totals disagree")
    return results, skipped, missing


def lookup(args):
    if args.year is not None and not re.fullmatch("20[0-9]{2}", args.year):
        raise Invalid("Expected a four-digit year")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700_000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Unexpected summary redirect")
    page = raw.decode("utf-8", "replace")
    latest, published, counts = summary(page, today)
    end = latest
    if args.annual and latest.month != 12:
        end = latest.replace(year=latest.year - 1, month=12, day=31)
        counts = None  # The monthly headcount and cross-check refer to a different period.
    year = end.year if args.year is None else int(args.year)
    if year > end.year:
        raise Invalid(f"Latest year is {end.year}")
    link = URL
    if counts is not None and args.sector is None and year == end.year:
        rows = [dict(sector="Grand Total", enrolments=counts[1], commencements=counts[2])]
        skipped, missing, total = [], [], 1
    else:
        link = workbook_url(page, end)
        data, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=35)
        if final != link:
            raise ValueError("Unexpected workbook redirect")
        rows, skipped, missing = extract(data, end, year, counts)
        total = len(SECTORS)
        if args.sector != "all":
            rows = [r for r in rows if r["sector"] == SECTORS[args.sector or "total"]]
        if not rows:
            problems = skipped + ["Missing " + name for name in missing]
            raise ValueError("No verifiable selected sector. " + ", ".join(problems))
    if counts is not None and year == end.year:
        for r in rows:
            if r["sector"] == "Grand Total":
                r["students"] = counts[0]
    warning = None
    if (today - latest).days > 90:
        warning = f"Latest reporting month ({latest:%Y-%m}) ended over 90 days ago"
    meta = provenance(link, OWNER, licence=LICENCE, latest_data=end.strftime("%Y-%m"))
    meta.update(summary_url=URL, page_date=published.isoformat(), period_start=f"{year}-01",
                period_end=f"{year}-{end.month:02}", returned=len(rows), total_expected=total,
                partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped),
                missing_sectors=missing, paging_complete=True,
                warning=warning, units="counts", note=NOTE)
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(OWNER, LICENCE, m["summary_url"], sep="\n")
    if m["source_url"] != URL:
        print(m["source_url"])
    print("{period_start} to {period_end} | page {page_date} | retrieved {retrieved_at} | "
          "{returned} of {total_expected} rows".format(**m))
    print(m["note"])
    if m["warning"]:
        print("Warning.", m["warning"])
    if m["skipped"]:
        print(f"Skipped {m['skipped_count']} rows", ", ".join(m["skipped"]))
    if m["missing_sectors"]:
        print("Missing sectors", ", ".join(m["missing_sectors"]))
    for row in result["results"]:
        print("{sector} | enrolments {enrolments} | commencements {commencements}".format(**row),
              "| students " + str(row["students"]) if "students" in row else "")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sector", type=sector_key, choices=["all", *SECTORS],
                        help="Sector key or workbook label, all includes national total")
    parser.add_argument("--year", help="Year to compare through the latest reporting month or December with --annual")
    parser.add_argument("--annual", action="store_true", help="Use the latest complete December series")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, IndexError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError,
            OSError, EOFError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify international student data: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
