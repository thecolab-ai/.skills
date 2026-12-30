#!/usr/bin/env python3
"""Read PAYE wage and salary bands for a March year from Inland Revenue."""
import argparse
import html
import unicodedata
from datetime import date, datetime
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.ird.govt.nz"
BASE = f"https://{HOST}"
URL = BASE + "/about-us/tax-statistics/revenue-refunds/wage-salary-distributions/wage-and-salary-statistics-datasets"
OWNER = "Inland Revenue"
RIGHTS = "Crown copyright © Inland Revenue, CC BY 4.0 with exclusions."
NOTE = ("Gross PAYE wage and salary income includes part-year and part-time earners and children. "
        "Excludes non-earners. Years through March 2015 use sample estimates. From 2016 the full "
        "population is used. Historical data can be revised. Band labels change between years and can share endpoints. Do not infer boundary assignments.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class Listing(HTMLParser):
    """Require the selected download to be visible on a single listing page."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = {k: v or "" for k, v in attrs}
        if "next" in attrs.get("rel", "").lower().split():
            raise ValueError("Incomplete listing")
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        hidden = (self.stack and self.stack[-1][1]) or (
            tag in ("del", "s", "strike", "template", "script", "style", "noscript")
            or "hidden" in attrs or attrs.get("aria-hidden", "").lower() == "true"
            or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|text-decoration[^:]*:[^;]*line-through",
                         attrs.get("style", ""), re.I))
        self.stack.append((tag, hidden))
        if tag == "a" and not hidden:
            self.links.append(attrs.get("href"))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def verify(self, body, link):
        self.feed(body)
        self.close()
        if self.links.count(link) != 1:
            raise ValueError("Missing or withdrawn workbook")


def release(body, today):
    if ("<title>Wage and salary statistics datasets</title>" not in body
            or not body.rstrip().endswith("</html>")):
        raise ValueError("Unexpected or incomplete dataset listing")
    links = re.findall(r"""href=["']?(/-/media/[\w./-]+/wage-and-salary-distributions-for-individuals\.xlsx(?:\?modified=\d+)?)(?=["'\s>])""", body)
    stamps = re.findall(r'class="ir-latest-date-value">([^<]+)</span>', body)
    editions = re.findall(r"new data for the (20\d\d) March year", body)
    if len(links) != 1 or len(stamps) != 1 or len(editions) != 1:
        raise ValueError("Cannot identify one dated wage workbook")
    published = datetime.strptime(stamps[0].strip(), "%d %b %Y").date()
    latest = date(int(editions[0]), 3, 31)
    if not latest <= published <= today:
        raise ValueError("Future or inconsistent wage release")
    Listing().verify(body, links[0])
    return BASE + links[0], published, latest


def workbook(raw):
    """Read only the labelled wage table. Do not execute spreadsheet formulas."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(name):
            path = "xl/" + name + ("" if name.endswith(".rels") else ".xml")
            if z.namelist().count(path) != 1 or z.getinfo(path).file_size > 4_000_000:
                raise ValueError("Missing or oversized worksheet component")
            return ET.fromstring(z.read(path))

        sheets = xml("workbook").findall(".//{*}sheet")
        if len(sheets) < 3 or sheets[2].get("name") != "Tables - wage and salary":
            raise ValueError("Wage table moved")
        rid = sheets[2].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        targets = [r.get("Target") for r in xml("_rels/workbook.xml.rels") if r.get("Id") == rid]
        if targets != ["worksheets/sheet3.xml"]:
            raise ValueError("Unexpected table reference")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")) for s in xml("sharedStrings")]
        table = {}
        for cell in xml("worksheets/sheet3").findall(".//{*}row/{*}c"):
            match = re.fullmatch(r"([A-Z]{1,3})(\d+)", cell.get("r", ""))
            if not match:
                raise ValueError("Missing cell coordinate")
            column, number = match.groups()
            col = 0
            for letter in column:
                col = 26 * col + ord(letter) - 64
            row = table.setdefault(int(number), {})
            if col in row:
                raise ValueError("Duplicate cell coordinate")
            value = cell.findtext("{*}v")
            if cell.get("t") == "s":
                value = strings[int(value)] if value and value.isdigit() and int(value) < len(strings) else None
            elif cell.get("t", "n") != "n":
                value = None
            row[col] = " ".join(value.split()) if value else None
        return table


def columns(table, latest):
    if table.get(1, {}).get(1) != "individuals with wage or salary income: Year ended 31 March":
        raise ValueError("Missing March-year heading")
    years = {}
    label = None
    expected = 1
    headers = table.get(4, {})
    for col, value in sorted(table.get(3, {}).items()):
        if value and col != expected:
            raise ValueError("Missing or shifted wage column")
        if value == "wage income":
            label = col
            expected += 1
        elif value:
            if (not label or not re.fullmatch("20[0-9]{2}", value) or int(value) in years
                    or headers.get(col) != "Number of individuals"
                    or headers.get(col + 1) != "Wage/salary income ($M)"):
                raise ValueError("Changed wage band columns or units")
            years[int(value)] = (label, col)
            expected += 2
    if not years or list(years) != list(range(2001, latest.year + 1)):
        raise ValueError("Wage table years do not agree with the release")
    return years


def amounts(row, col):
    count, value = row.get(col), row.get(col + 1)
    if not count or not re.fullmatch(r"[0-9]{1,9}", count) or not value:
        return None
    try:
        amount = float(value)
    except ValueError:
        return None
    if not math.isfinite(amount) or amount < 0:
        return None
    return dict(individuals=int(count), wage_salary_income_nzd_millions=round(amount, 8))


def dollars(text):
    return int(text.replace(",", "").replace(" million", "000000").replace("k", "000"))


def band_key(label):
    """Match the same endpoints even when currency signs, grouping or suffixes differ."""
    # plain() folds dashes into spaces. Do not lose a minus sign on either endpoint.
    if re.search(r"(?:^|over|to|[-‐‑‒–—−]|\$)\s*[-‐‑‒–—−]", html.unescape(label).strip(), re.I):
        raise Invalid("Use positive wage endpoints")
    text = plain(label)
    amount = r"\$?((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,9})(?:k| million)?)"
    over = re.fullmatch("over " + amount, text)
    if over:
        return ("over", dollars(over[1]))
    span = re.fullmatch(amount + " (?:to )?" + amount, text)
    if span:
        return (dollars(span[1]), dollars(span[2]))
    return text


def bands(table, label, col):
    rows, skipped, warnings, boundaries = [], [], [], []
    expected, ended = 1, False
    for number, row in sorted(table.items()):
        if number < 7:
            continue
        name = row.get(label)
        if name == "Total":
            total = amounts(row, col)
            break
        if not name and not (row.get(col) or row.get(col + 1)):
            continue
        if ended:
            raise ValueError("Unexpected rows after open-ended band")
        span = re.fullmatch(r"\$(\d[\d,]*)\s*[-‐‑‒–—]\s*\$(\d[\d,]*|1 million)", name or "")
        over = re.fullmatch(r"Over \$(\d+k|\d[\d,]*|1 million)", name or "")
        if not span and not over:
            skipped.append(f"row {number}: {name}" if name else f"row {number}")
            expected = None
            continue
        if span:
            low, upper = dollars(span[1]), dollars(span[2])
            if upper < low:
                skipped.append(name)
                expected = None
                continue
        else:
            low = dollars(over[1]) + 1
            ended = True
        if expected is not None and low == expected - 1 and expected > 1:
            boundaries.append(low)
        elif expected is not None and low != expected:
            raise ValueError("Gap or overlap in wage bands")
        expected = None if ended else upper + 1
        pair = amounts(row, col)
        if pair is None:
            skipped.append(name)
        else:
            rows.append(dict(band=name, **pair))
    else:
        raise ValueError("Missing published total")
    if not rows or not total or not ended:
        raise ValueError("Incomplete wage table")
    if not skipped:
        for field in total:
            if not math.isclose(sum(row[field] for row in rows), total[field], rel_tol=1e-12):
                warnings.append(f"Published {field} total differs from the sum of bands")
    return rows, total, skipped, warnings, boundaries


def quantiles(table, year, label, col):
    """Read the published upper boundaries and group incomes, without interpolation."""
    if year < 2019:
        raise Invalid("Published deciles and top percentiles start in March 2019")
    results, skipped = [], []
    previous = 0
    for heading, kind, first in (("Decile", "decile", 1), ("Top 10%", "percentile", 91)):
        header, = [n for n, row in table.items() if row.get(label) == heading]
        if (table.get(header - 1, {}).get(col) not in (str(year), f"{year} R")
                or table[header].get(col) != "Wage/salary at upper boundary ($)"
                or table[header].get(col + 1) != "Wage/salary income ($M)"):
            raise ValueError(f"Changed {heading} year or units")
        for i in range(10):
            row = table.get(header + 3 + i, {})
            number = first + i
            try:
                if row.get(label) != str(number):
                    raise ValueError("Missing or shifted group")
                income = float(row.get(col + 1) or "nan")
                upper = None if i == 9 else float(row.get(col) or "nan")
                if (not math.isfinite(income) or income < 0 or (i == 9 and row.get(col) is not None)
                        or (upper is not None and (not math.isfinite(upper) or upper <= 0))):
                    raise ValueError("Invalid group income or boundary")
            except ValueError:
                skipped.append(f"{kind} {number}")
                continue
            if upper is not None:
                if upper < previous:
                    raise ValueError("Decreasing wage boundaries")
                previous = upper
            results.append(dict(group=kind, number=number, upper_boundary_nzd=upper,
                                wage_salary_income_nzd_millions=round(income, 8)))
    if not results:
        raise ValueError("No verifiable distribution groups")
    return results, skipped


def quantile_warnings(rows, total):
    warnings = [] if total else ["Unreadable published year total"]
    income = "wage_salary_income_nzd_millions"
    deciles = {r["number"]: r[income] for r in rows if r["group"] == "decile"}
    top = [r[income] for r in rows if r["group"] == "percentile"]
    # Allow sub-dollar differences in the stored sums (units are NZD millions).
    if total and len(deciles) == 10 and abs(sum(deciles.values()) - total[income]) > 1e-6:
        warnings.append("Published annual income differs from sum of deciles")
    if 10 in deciles and len(top) == 10 and abs(sum(top) - deciles[10]) > 1e-6:
        warnings.append("Decile 10 income differs from sum of percentiles 91–100")
    return warnings


def download(url, **options):
    body, _, final_url = nzfetch.fetch_bytes(url, **options)
    if final_url != url:
        raise ValueError("Unexpected redirect from published source")
    return body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="year ended 31 March, default latest")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--band", help="Published band endpoints or open-ended label")
    mode.add_argument("--quantiles", action="store_true", help="Published deciles and top percentiles from 2019")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        page = download(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000).decode("utf-8")
        today = datetime.now(NZ).date()
        link, published, latest = release(page, today)
        raw = download(link, allowed_hosts={HOST}, timeout=20, max_bytes=2_000_000)
        table = workbook(raw)
        years = columns(table, latest)
        year = latest.year if args.year is None else args.year
        if year not in years:
            raise Invalid(f"Choose a March year from {min(years)} to {latest.year}")
        if args.quantiles:
            label, col = years[year]
            rows, skipped = quantiles(table, year, label, col)
            total_row, = [row for row in table.values() if row.get(label) == "Total"]
            total = amounts(total_row, col)
            warnings = quantile_warnings(rows, total)
            boundaries = []
        else:
            rows, total, skipped, warnings, boundaries = bands(table, *years[year])
        count = len(rows)
        if args.band is not None:
            name = band_key(args.band)
            rows = [r for r in rows if band_key(r["band"]) == name]
            if not rows:
                if skipped:
                    raise ValueError("Cannot verify requested band in incomplete table")
                raise Invalid("Use the exact band label for the selected year")
        meta = provenance(link, OWNER, licence=RIGHTS, latest_data=latest.isoformat())
        meta.update(dataset=URL, page_updated=published.isoformat(), year_ended=date(year, 3, 31).isoformat(),
                    band_units="NZD", shared_label_boundaries_nzd=boundaries,
                    published_total=total, note=NOTE, warnings=warnings,
                    total=count + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped))
        if args.quantiles:
            meta["note"] += (" Upper boundaries are NZD. Group income is in NZD millions. Percentiles "
                             "91 through 100 subdivide decile 10. The last groups have no upper boundary.")
        if (today - latest).days > 600:
            meta["note"] += " Latest wage period ended over 600 days ago. Data may be stale."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify wage distribution: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
