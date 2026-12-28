#!/usr/bin/env python3
"""Read Safe Work Australia calendar- or financial-year worker fatality counts and rates."""
import argparse
import html
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "data.safeworkaustralia.gov.au"
URL = f"https://{HOST}/datasets/work-related-fatalities-data"
# Some page selectors are plain numbered links without a rel attribute.
PAGE_LINK = (r"""<a\b[^>]*\shref\s*=\s*["']?(?:(?:https://""" + re.escape(HOST) + r")?"
             + re.escape(urlsplit(URL).path) + r"""/?)?\?(?:[^"'<>]*&(?:amp;)?)?page=\d+""")
OWNER = "Safe Work Australia"
LICENCE = "© Commonwealth of Australia. CC BY 4.0. Selected and reformatted."
OPTIONS = dict(timeout=20, max_bytes=3_000_000, allowed_hosts={HOST})
PLACES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland",
          "SA": "South Australia", "WA": "Western Australia", "TAS": "Tasmania",
          "NT": "Northern Territory", "ACT": "Australian Capital Territory", "AU": "Total"}
COLUMNS = "BCDEFGHIJK"
NOTE = ("Worker traumatic injury deaths by calendar year and location of death. "
        "Rates per 100,000 workers, shown to one decimal. NP or missing means unknown. "
        "AU is the published national total. Small counts can fluctuate.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(text):
    key = plain(text)
    if key == "australia":
        return "AU"
    for code, label in PLACES.items():
        if key in (code.casefold(), plain(label)):
            return code
    raise argparse.ArgumentTypeError("Use a state or territory name, code or AU")


def financial_label(end):
    return f"{end - 1}-{str(end)[-2:]}"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page):
    if "</html>" not in page or re.search(PAGE_LINK + "|" + NEXT_REL, page, re.I):
        raise ValueError("Incomplete or paged dataset index")
    path, = set(re.findall(r'href="(/sites/default/files/\d{4}-\d{2}/'
                           r'traumatic_injury_fatalities_detailed_data_file(?:_\d+)?\.xlsx)"', page))
    updated, = set(re.findall(r"Data last updated</td><td>([^<]+)</td>", page))
    year, = set(re.findall(r"Temporal coverage</td><td>January \d{4} - December (\d{4})</td>", page))
    return f"https://{HOST}{path}", datetime.strptime(updated, "%d %B %Y").date(), int(year)


def sheets(body, financial=False):
    selected = ("Table 7.3", "Table 7.4") if financial else ("Table 7.1", "Table 7.2")
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 4_000_000:
                raise ValueError("Oversized workbook component")
            return ET.fromstring(z.read(path))

        book = xml("xl/workbook.xml")
        if book.find("{*}workbookPr").get("date1904", "0") not in ("0", "false"):
            raise ValueError("Unexpected date system")
        targets = {r.attrib["Id"]: r.attrib["Target"] for r in xml("xl/_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        tables = {}
        for sheet in book.findall(".//{*}sheet"):
            name = sheet.attrib["name"]
            if name != "Cover page" and name not in selected:
                continue
            if name in tables:
                raise ValueError("Duplicate location sheet")
            rid = next(v for k, v in sheet.items() if k.endswith("}id"))
            cells = {}
            for cell in xml("xl/" + targets[rid]).findall(".//{*}c"):
                ref = cell.attrib["r"]
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                if ref in cells:
                    raise ValueError("Duplicate worksheet cell")
                if cell.get("t") == "s" and value.isdecimal() and int(value) < len(strings):
                    value = strings[int(value)]
                elif cell.get("t", "n") not in ("n", "str"):
                    if name == "Cover page" or not re.fullmatch(r"[A-K](?:[89]|1[0-6])", ref):
                        raise ValueError("Unknown worksheet cell type")
                    value = value if cell.get("t") == "e" else "unreadable"
                cells[ref] = value.strip()
            tables[name] = cells
        return tables


def location_rows(table, years, number, metric):
    period = "financial" if number in (3, 4) else "calendar"
    expected = (f"Table 7.{number}. Fatalities ({metric}) by Location (State/Territory), "
                f"10 years ({period}) to {years[-1]}")
    if table["A1"] != expected or table["A6"] != f"Fatalities ({metric})":
        raise ValueError("Unexpected location table")
    if [table[c + "7"] for c in COLUMNS] != list(map(str, years)):
        raise ValueError(f"Missing or shifted {period} years")
    if any(not re.fullmatch(r"[A-K](?:[1-9]|1[0-6])", ref) for ref in table):
        raise ValueError("Unexpected location rows or columns")
    labels = [table.get(f"A{i}") for i in range(8, 17)]
    locations = {label: str(i) for i, label in enumerate(labels, 8) if labels.count(label) == 1}
    if len(set(PLACES.values()) - set(labels)) > 1:
        raise ValueError("Unexpected state or territory coverage")
    return {(place, y): table.get(c + locations[label], "")
            for place, label in PLACES.items() if label in locations for c, y in zip(COLUMNS, years)}


def extract(tables, updated, end, today, financial=False):
    cover = tables["Cover page"]
    published = date(1899, 12, 30) + timedelta(days=int(cover["A7"]))
    if (cover["A1"] != f"Safe Work Australia – Traumatic Injury Fatalities detailed data file {end}"
            or cover["A6"] != "Published:" or cover["A5"] != str(end)
            or published.year != end + 1 or updated.year != published.year
            or max(updated, published) > today):
        raise ValueError("Inconsistent or future annual release")
    years = range(end - 9, end + 1)
    if financial:
        years = [financial_label(y) for y in years]
    first = 3 if financial else 1
    counts = location_rows(tables[f"Table 7.{first}"], years, first, "count")
    rates = location_rows(tables[f"Table 7.{first + 1}"], years, first + 1, "rate")
    records = {}
    for year in years:
        # A bad rate label must not disable validation of a complete count sheet.
        numbers = {}
        for place in PLACES:
            raw = counts.get((place, year), "")
            if raw.isdecimal():
                numbers[place] = int(raw)
        if len(numbers) == len(PLACES) and sum(n for k, n in numbers.items() if k != "AU") != numbers["AU"]:
            raise ValueError(f"Inconsistent total for {year}")
        results = []
        for place, label in PLACES.items():
            if (place, year) not in counts or (place, year) not in rates:
                continue
            n, rate = counts[place, year], rates[place, year]
            count = numbers.get(place)
            value = None
            if re.fullmatch(r"\d{1,6}(?:\.\d+)?", rate):
                value = float(Decimal(rate).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            results.append(dict(year=year, state=place, location=label, worker_deaths=count,
                                count_marker=None if count is not None else n or "missing",
                                rate_per_100000_workers=value,
                                rate_marker=None if value is not None else rate or "missing"))
        if all(r["count_marker"] for r in results) or all(r["rate_marker"] for r in results):
            raise ValueError(f"Missing series for {year}")
        records[year] = results
    return published.isoformat(), records


def fetch_file(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    if not body:
        raise ValueError("Empty source file")
    return body


def fetch_text(url, **options):
    return fetch_file(url, **options).decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=state_code, help="state or territory name or code, AU for total")
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--financial-year", metavar="YYYY-YY", help="financial year as published, e.g. 2024-25")
    period.add_argument("--year", type=int, help="calendar year, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        link, updated, end = release(fetch_text(URL, **OPTIONS))
        year = end if args.year is None else args.year
        financial = args.financial_year is not None
        if financial:
            year = re.sub(r"[‐-―−]", "-", args.financial_year.strip())
            if year not in [financial_label(y) for y in range(end - 9, end + 1)]:
                raise InputError(f"Choose a financial year from {financial_label(end - 9)} to {financial_label(end)}")
        elif not end - 9 <= year <= end:
            raise InputError(f"Choose a calendar year from {end - 9} to {end}")
        body = fetch_file(link, **OPTIONS)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        published, records = extract(sheets(body, financial), updated, end, today, financial)
        warning = NOTE.replace("calendar", "financial") if financial else NOTE
        if (today - min(updated, date.fromisoformat(published))).days > 550:
            warning = "Annual release over 550 days old. " + warning
        rows = [r for r in records[year] if not args.state or r["state"] == args.state]
        found = {r["state"] for r in records[year]}
        skipped = [dict(state=code, location=label, reason="Missing or ambiguous location label")
                   for code, label in PLACES.items() if code not in found]
        if skipped:
            warning += f" Skipped {len(skipped)} locations: " + ", ".join(r["location"] for r in skipped)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=financial_label(end) if financial else str(end))
        meta.update(workbook=link, published=published, catalogue_updated=updated.isoformat(),
                    period="financial" if financial else "calendar",
                    total=len(PLACES), returned=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped) or any(r["count_marker"] or r["rate_marker"] for r in rows), warning=warning)
        if not rows:
            return error_envelope(6, "Cannot verify the requested location. " + warning, meta)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            OverflowError, StopIteration, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify Safe Work Australia location tables: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE, meta["workbook"], "published", meta["published"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "rows.", meta["warning"])
        print("Year | Location | Worker deaths | Rate per 100,000 workers")
        for r in data["results"]:
            print(r["year"], r["location"], r["count_marker"] or r["worker_deaths"],
                  r["rate_marker"] or r["rate_per_100000_workers"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
