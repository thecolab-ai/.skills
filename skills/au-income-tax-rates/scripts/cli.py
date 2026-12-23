#!/usr/bin/env python3
"""Read one ATO individual income tax table for a named income year."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/tax-rates-"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
TABLES = {
    "resident": ("australian-residents", "Resident", ("full year", "tax-free threshold", "Medicare levy surcharge")),
    "foreign": ("foreign-residents", "Foreign resident", ("full year", "Medicare levy")),
    "working-holiday": ("working-holiday-makers", "Working holiday maker", ("NDA", "417", "462")),
}
DOLLARS = r"\$[1-9]\d{0,2}(?:,\d{3})*"
RATE = r"\d+(?:\.\d+)?c for each \$1"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def year_label(value):
    match = re.fullmatch(r"(20\d\d)[–-](\d\d)", value)
    if not match or int(match[1]) < 2019 or (int(match[1]) + 1) % 100 != int(match[2]):
        raise InputError("Supply an income year from 2019-20 in YYYY-YY form")
    return value.replace("-", "–")


def bracket_rows(table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr"):
        raise ValueError("Missing or incomplete income tax rows")
    headers = [clean(cell) for cell in re.findall(r"<th>(.*?)</th>", rows[0], re.S)]
    if headers != ["Taxable income", "Tax on this income"]:
        raise ValueError("Unexpected income tax columns")
    results = []
    previous = None
    for i, row in enumerate(rows[1:]):
        if row.count("<td") != 2:
            raise ValueError("Expected two cells per bracket")
        band, tax = [clean(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
        last = i == len(rows) - 2
        pattern = rf"(\$?0|{DOLLARS})" + (" and over" if last else rf" [–-] ({DOLLARS})")
        bounds = re.fullmatch(pattern, band)
        if not bounds:
            raise ValueError("Unrecognised income band or missing final bracket")
        lower = int(bounds[1].lstrip("$").replace(",", ""))
        if lower != (previous + 1 if i else 0):
            raise ValueError("Income bands overlap or have gaps")
        if i:
            formula = rf"(?:{DOLLARS} plus )?{RATE} over \${previous:,}"
        else:
            formula = rf"Nil|{RATE}"
        if not re.fullmatch(formula, tax):
            raise ValueError("Unexpected tax wording or mismatched threshold")
        if not last:
            previous = int(bounds[2][1:].replace(",", ""))
            if previous < lower:
                raise ValueError("Inverted income band")
        results.append({"taxable_income": band, "tax_on_this_income": tax})
    if len(results) < 2:
        raise ValueError("Incomplete tax table")
    return results


def parse_page(page, category, year, today):
    _, title, checks = TABLES[category]
    date_text, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(date_text), "Last updated %d %B %Y").date()
    if updated > today:
        raise ValueError("Future ATO page date")
    intro = page.split("<table>", 1)[0].split("<p>Use these ", 1)[1]
    intro = re.split(r"<h2|<p>Use the |<ul>\s*<li><a href=\"/calculators", intro, maxsplit=1)[0]
    # Preserve list boundaries, especially the two alternative WHM conditions.
    lines = re.findall(r"<(p|li)>(.*?)</\1>", "<p>Use these " + intro, re.S)
    scope = "\n".join(("- " if tag == "li" else "") +
                      clean(value).replace(" .", ".").removesuffix(", see:") for tag, value in lines)
    if not all(word in scope for word in checks):
        raise ValueError("Missing applicability or levy notes")
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if not tables or len(tables) != page.count("<table>"):
        raise ValueError("Missing or incomplete ATO tables")
    matches = []
    recognised = False
    for table in tables:
        caption = re.search(r"<caption>(.*?)</caption>", table, re.S)
        if caption:
            label = clean(caption[1])
            match = re.fullmatch(title + r" tax rates(?: for)? (20\d\d[–-]\d\d)", label)
            if match:
                recognised = True
                if match[1].replace("-", "–") == year:
                    matches.append((label, table))
    if not recognised:
        raise ValueError("No recognised ATO captions for selected category")
    if not matches:
        raise InputError(f"No matching {category} table for {year} on the ATO page. Rates unknown.")
    (label, table), = matches
    rows = bracket_rows(table)
    return rows, dict(latest_data=updated.isoformat(), income_year=year, caption=label,
                      applicability=scope, currency="AUD", total=len(rows), complete=True)


def lookup(argv):
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("rates", help="read a published schedule")
    cmd.add_argument("category", choices=TABLES)
    cmd.add_argument("year", help="income year, e.g. 2025-26")
    cmd.add_argument("--json", action="store_true", help="machine-readable output")
    url = BASE + TABLES["resident"][0]
    try:
        args = parser.parse_args(argv)
        url = BASE + TABLES[args.category][0]
        year = year_label(args.year)
        page = nzfetch.fetch_text(url, timeout=10, max_bytes=3_000_000, allowed_hosts={"www.ato.gov.au"})
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, notes = parse_page(page, args.category, year, today)
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, IndexError) as exc:
        code, message = 6, f"Cannot verify ATO table: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {caption} | AUD | all {total} bands\n{applicability}".format(**info))
        for row in result["results"]:
            print("{taxable_income}  |  {tax_on_this_income}".format(**row))
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
