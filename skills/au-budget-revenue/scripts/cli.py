#!/usr/bin/env python3
"""Read Australian Government annual budget receipts and revenue in AUD millions or as a published share of GDP."""
import html, re, unicodedata
import argparse
import csv
import io
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "budget.gov.au"
BASE = "https://budget.gov.au"
PAGE = BASE + "/content/bp1/index.htm"
OWNER = "Australian Government Department of the Treasury"
TERMS = "© Commonwealth of Australia. CC BY 4.0 with exceptions https://budget.gov.au/legal-notices.htm"
TABLES = {"cash": (1, "receipts"), "accrual": (3, "revenue")}
NOTE = ("Annual Budget Paper No. 1 vintage only. Later updates and final outcomes may differ. "
        "Includes components, deductions and subtotals. Do not sum rows.")
LABELS = (
    "Gross income tax withholding", "Gross other individuals and trusts", "less: Refunds",
    "Total individuals and other withholding", "Fringe benefits tax", "Company tax",
    "Superannuation fund taxes", "Resource rent taxes", "Income taxation receipts",
    "Goods and services tax", "Wine equalisation tax", "Luxury car tax", "Other sales taxes",
    "Total sales taxes", "Fuel excise", "Other excise", "Total excise duty", "Customs duty",
    "Carbon pricing mechanism", "Major bank levy", "Agricultural levies", "Other taxes",
    "Total other indirect taxation receipts", "Indirect taxation receipts", "Taxation receipts",
    "Interest", "Dividends and other", "Non-taxation receipts", "Total receipts",
)

GDP_LABELS = (
    "Income tax - Gross ITW", "Income tax - Gross other ind.", "Income tax - Refunds",
    "Income tax - Total ind. & w'holding", "Income tax - FBT", "Income tax - Super funds",
    "Income tax - Companies", "Income tax - RRT", "Total income tax", "Indirect tax - Sales taxes",
    "Indirect tax - Excise & Customs duty", "Indirect tax - CPM", "Indirect tax - Other tax",
    "Total indirect tax", "Total tax receipts", "Total non-tax receipts", "Total receipts",
)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query != requested.query):
        raise ValueError("Redirect changed the requested source or query")
    return body.decode("utf-8", "replace")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def valid_year(label):
    return re.fullmatch(r"(?:19|20)[0-9]{2}-[0-9]{2}", label) and (int(label[:4]) + 1) % 100 == int(label[-2:])


def paper(page, basis, today, gdp=False):
    title, = re.findall(r"<title>Budget Paper No\. 1 \| Budget (.*?)</title>", page)
    budget = html.unescape(title).replace("–", "-")
    if (not valid_year(budget) or int(budget[:4]) > today.year
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected budget title or pagination")
    number, label = TABLES[basis]
    caption = f"Table {number}: Australian Government ({basis}) {label} (online only)"
    if gdp:
        number += 1
        caption = (f"Table {number}: Major categories of ({basis}) {label} as a proportion "
                   "of gross domestic product (online only)")
    row, = [r for r in re.findall(r"<tr>.*?</tr>", page, re.S) if caption in r]
    path, = re.findall(r'href="([^"]+\.csv)"', row)
    if path != f"/content/bp1/download/bp1_s5-online_t{number}.csv":
        raise ValueError("Changed budget table link")
    return BASE + path, budget, caption


def year_column(cells, budget, year, gdp):
    if len(cells) < 6:
        raise ValueError("Incomplete year range")
    start = int(budget[:4])
    columns = {}
    suffix = "" if gdp else r" \(\$m\)"
    for index, cell in enumerate(cells, 1):
        m = re.fullmatch(r"([0-9]{4}-[0-9]{2})( \(est\))?" + suffix, cell.strip())
        if not m or not valid_year(m[1]) or m[1] in columns:
            raise ValueError("Invalid financial year, estimate marker or units")
        if bool(m[2]) != (int(m[1][:4]) >= start - 1):
            raise ValueError("Estimate flags inconsistent with budget year")
        columns[m[1]] = (index, bool(m[2]))
    if [int(y[:4]) for y in columns] != list(range(start + 4 - len(columns), start + 4)):
        raise ValueError("Incomplete or out-of-order budget years")
    if year not in columns:
        raise InputError(f"Year absent from this budget table ({min(columns)} to {max(columns)})")
    return columns[year]


def read_csv(text, basis, budget, year, gdp=False):
    header, *records = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    labels = [x.replace("receipts", TABLES[basis][1]) for x in (GDP_LABELS if gdp else LABELS)]
    if not header or header[0].strip() or not records or not all(records) or len(records[-1]) != len(header):
        raise ValueError("Incomplete CSV")
    if gdp:
        # Tables 2 and 4 put years down the first column and categories across.
        if header[1:] != [label + " (%)" for label in labels]:
            raise ValueError("Unexpected GDP categories, basis or units")
        index, estimated = year_column([r[0] for r in records], budget, year, True)
        values = records[index - 1][1:]
        if len(values) != len(labels):
            raise ValueError("Incomplete GDP row")
    else:
        if [r[0].strip() for r in records] != labels:
            raise ValueError("Unexpected category labels, basis or incomplete CSV")
        index, estimated = year_column(header[1:], budget, year, False)
        values = [r[index] if len(r) == len(header) else "" for r in records]
    rows, skipped = [], []
    pattern = r"-?[0-9]{1,3}(?:\.[0-9]+)?" if gdp else r"-?[0-9]{1,15}"
    for label, cell in zip(labels, values):
        value = cell.strip()
        if not re.fullmatch(pattern, value):
            skipped.append(label)
        elif gdp:
            rows.append(dict(category=label, percent_gdp=float(value)))
        else:
            rows.append(dict(category=label, aud_millions=int(value)))
    # Allow one unit of independent rounding, including tenths of a GDP percentage point.
    key = "percent_gdp" if gdp else "aud_millions"
    amounts = {r["category"]: Decimal(str(r[key])) for r in rows}
    tax, other, total = labels[-3 if gdp else -5], labels[-2], labels[-1]
    tolerance = Decimal("0.1") if gdp else 1
    if {tax, other, total} <= amounts.keys() and abs(amounts[tax] + amounts[other] - amounts[total]) > tolerance:
        raise ValueError("Total is inconsistent with tax and non-tax subtotals")
    return rows, estimated, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("basis", choices=TABLES)
    parser.add_argument("year", help="financial year YYYY-YY")
    parser.add_argument("--match", help="category substring or GST")
    parser.add_argument("--gdp", action="store_true", help="published percentage of GDP for major categories")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        year = re.sub(r"\s*[-/‐‑‒–—―−]\s*", "-", args.year.strip())
        needle = plain(args.match) if args.match is not None else ""
        if not valid_year(year) or (args.match is not None and not needle):
            raise InputError("Supply YYYY-YY and a non-empty category if filtering")
        if needle == "gst":
            needle = "goods and services tax"
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = fetch_text(PAGE, allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
        url, budget, caption = paper(page, args.basis, today, args.gdp)
        text = fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=250_000)
        rows, estimated, skipped = read_csv(text, args.basis, budget, year, args.gdp)
        selected = [r for r in rows if needle in plain(r["category"])]
        warning = f"Skipped {len(skipped)} due to invalid values: {', '.join(skipped)}"
        if not selected and any(needle in plain(label) for label in skipped):
            raise ValueError(warning)
        if not selected:
            raise InputError("No matching budget category")
        meta = dict(provenance(url, OWNER, licence=TERMS), latest_data=budget, budget_paper=PAGE,
                    financial_year=year, estimate=estimated, caption=caption,
                    units="percent of GDP" if args.gdp else "AUD million",
                    past_budget_year=today >= datetime(int(budget[:4])+1, 7, 1).date(),
                    total=len(rows) + len(skipped), returned=len(selected), complete_table=not skipped,
                    skipped_count=len(skipped), skipped=skipped, scope=NOTE)
        if skipped:
            meta["warning"] = warning
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, csv.Error) as exc:
        code, message = 6, f"Cannot verify Budget Paper No. 1: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Budget {latest_data} | {caption}".format(**info))
        print(info["financial_year"], "estimate" if info["estimate"] else "historical",
              "| {returned}/{total} rows | {units}".format(**info))
        print(NOTE)
        if info["skipped_count"]:
            print(info["warning"])
        if info["past_budget_year"]:
            print("Past budget year. Check for a newer publication.")
        for row in data["results"]:
            if "percent_gdp" in row:
                print("{category} | {percent_gdp}%".format(**row))
            else:
                print("{category} | {aud_millions:,}".format(**row))
        print("© Commonwealth of Australia | {source_url} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
