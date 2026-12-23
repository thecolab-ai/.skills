#!/usr/bin/env python3
"""Look up ATO study loan repayment tables or a June indexation rate."""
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

BASE = "https://www.ato.gov.au/tax-rates-and-codes/"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"repayment": "study-and-training-loan-minimum-repayment-income-and-rates",
         "indexation": "study-and-training-support-loans-indexation-rates"}
LOANS = ("HELP", "VSL", "SFSS", "SSL", "ABSTUDY SSL", "AASL")
DOLLARS = r"\$[1-9]\d{0,2}(?:,\d{3})*"
PERCENT = r"\d+(?:\.\d+)?%"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def table_rows(table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr"):
        raise ValueError("Incomplete ATO table")
    result = []
    for i, row in enumerate(rows):
        tag = "th" if i == 0 else "td"
        cells = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
        if len(cells) != 2 or row.count("<t") != 2:
            raise ValueError("Unexpected columns")
        result.append([clean(c) for c in cells])
    return result


def repayment(tables, year, page):
    matches = []
    for table in tables:
        caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
        caption = clean(caption)
        label = re.fullmatch(r"Table \d+: (20\d\d[–-]\d\d) repayment(?: income)? thresholds and rates", caption)
        if not label:
            raise ValueError("Unknown repayment table caption")
        if label[1].replace("-", "–") == year:
            matches.append((caption, table))
    if not matches:
        raise InputError(f"Repayment schedule for {year} not found on ATO page")
    (caption, table), = matches
    header, *bands = table_rows(table)
    marginal = int(year[:4]) >= 2025
    if marginal:
        if header != ["Repayment income", "Repayment on this income"] or "using marginal rates" not in page:
            raise ValueError("Missing marginal repayment basis")
        basis = "Marginal schedule. The top band uses total repayment income."
    else:
        if (header[0] not in ("Repayment income", "Repayment income range")
                or header[1] not in ("Repayment rate", "Repayment rate (% of repayment income)")
                or "applying the relevant repayment rate to your total" not in page):
            raise ValueError("Missing total-income repayment basis")
        basis = "Rate applies to total repayment income."
    if len(bands) != (4 if marginal else 19) or bands[0][1] != "Nil":
        raise ValueError("Changed repayment band count or first band")
    lower = 0
    rows = []
    for i, (band, amount) in enumerate(bands):
        last = i == len(bands) - 1
        if not marginal and i == 0:
            limit = re.fullmatch(rf"Below ({DOLLARS})", band)
            if not limit:
                raise ValueError("Missing initial threshold")
            lower = int(limit[1][1:].replace(",", ""))
        else:
            start = re.escape(f"${lower:,}")
            suffix = (" and over" if marginal else " and above") if last else rf"\s*[–-]\s*({DOLLARS})"
            match = re.fullmatch(start + suffix, band)
            if not match:
                raise ValueError("Missing, overlapping or unexpected repayment band")
            if i and marginal:
                pattern = (r"\d+(?:\.\d+)?% of your total repayment income" if last else
                           rf"(?:{DOLLARS} plus )?\d+(?:\.\d+)?c for each \$1 over \${lower - 1:,}")
                if not re.fullmatch(pattern, amount):
                    raise ValueError("Unexpected marginal wording or threshold")
            elif i and not re.fullmatch(PERCENT, amount):
                raise ValueError("Missing repayment percentage")
            if not last:
                upper = int(match[1][1:].replace(",", ""))
                if upper < lower:
                    raise ValueError("Inverted band")
                lower = upper + 1
        rows.append(dict(repayment_income=band, repayment=amount))
    return rows, dict(caption=caption, income_year=year, basis=basis, currency="AUD")


def indexation(tables, year, page):
    table, = tables
    header, *records = table_rows(table)
    if (header != ["Year", "Indexation rate"] or "<caption>Indexation rate table</caption>" not in table
            or "On 1 June each year" not in clean(page) or "unpaid for more than 11 months" not in clean(page)):
        raise ValueError("Changed indexation basis")
    entries = {}
    for y, rate in records:
        if (not re.fullmatch(r"20\d{2}", y) or y in entries
                or not re.fullmatch(rf"{PERCENT}(?: \(previously {PERCENT}\))?", rate)):
            raise ValueError("Invalid indexation year or rate")
        entries[y] = rate
    if len(entries) != int(max(entries)) - int(min(entries)) + 1:
        raise ValueError("Gap in indexation years")
    if year not in entries:
        raise InputError(f"No published ATO indexation rate for {year}")
    return [dict(applies_on=year + "-06-01", indexation_rate=entries[year])], dict(
        caption=f"Indexation rate on 1 June {year}", basis="Applies to the part unpaid for more than 11 months.")


def parse_page(page, command, year, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    if updated > today or not all(f"({loan})" in page for loan in LOANS):
        raise ValueError("Future page date or changed loan types")
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if not tables or len(tables) != page.count("<table") or 'rel="next"' in page:
        raise ValueError("Missing, truncated or paged ATO tables")
    reader = repayment if command == "repayment" else indexation
    rows, notes = reader(tables, year, page)
    notes.update(latest_data=updated.isoformat(), loans=LOANS, total=len(rows), complete=True)
    return rows, notes


def lookup(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("year", help="YYYY-YY income year for repayment, YYYY for indexation")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = BASE + PAGES["repayment"]
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.command]
        year = args.year.replace("-", "–")
        if args.command == "repayment":
            if not re.fullmatch(r"20\d\d–\d\d", year) or (int(year[:4]) + 1) % 100 != int(year[-2:]):
                raise InputError("Supply the income year as YYYY-YY")
        elif not re.fullmatch(r"20\d\d", year):
            raise InputError("Supply a calendar year as YYYY")
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, notes = parse_page(page, args.command, year, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO loan table: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO | {caption} | {total} rows | {basis}".format(**info))
        print(", ".join(LOANS))
        for row in data["results"]:
            if "repayment" in row:
                print("AUD {repayment_income} | {repayment}".format(**row))
            else:
                print("{applies_on} | {indexation_rate}".format(**row))
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
