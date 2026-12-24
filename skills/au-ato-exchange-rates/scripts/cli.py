#!/usr/bin/env python3
"""Look up ATO monthly foreign exchange averages and quote counts."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/foreign-exchange-rates-"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
CURRENCIES = {
    "CAD": "Canadian dollar", "CNY": "Chinese renminbi", "EUR": "European euro",
    "HKD": "Hong Kong dollar", "INR": "Indian rupee", "IDR": "Indonesian rupiah",
    "JPY": "Japanese yen", "MYR": "Malaysian ringgit", "TWD": "New Taiwan dollar",
    "NZD": "New Zealand dollar", "PGK": "Papua New Guinean kina", "PHP": "Philippine peso",
    "SGD": "Singapore dollar", "KRW": "South Korean won", "CHF": "Swiss franc",
    "THB": "Thai baht", "GBP": "UK pound sterling", "USD": "United States dollar",
    "VND": "Vietnamese dong",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def cells(row, header=False):
    found = re.findall(r"<(t[hd])\b[^>]*>(.*?)</\1>", row, re.S)
    if row.count("<t") != 7 or [tag for tag, _ in found] != ["th"] + ["th" if header else "td"] * 6:
        raise ValueError("Unexpected columns")
    return [clean(value) for _, value in found]


def quarter(table, number, months, codes, through):
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    names = ", ".join(d.strftime("%B") for d in months)
    if clean(caption) != f"Table {number}: Foreign currency equivalent to A$1 monthly averages for {names} {months[0].year}":
        raise ValueError("Unexpected quarter or exchange direction")
    header, *rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    labels = [f"{d:%B %Y} {col}" for d in months for col in ("average", "quotes")]
    if cells(header, True) != ["Country and currency", *labels] or table.count("<tr") != len(rows) + 1:
        raise ValueError("Changed dates or headings")
    data = {}
    for code, row in zip(codes, rows, strict=True):
        name, *values = cells(row)
        if name != CURRENCIES[code]:
            raise ValueError("Changed currency coverage")
        for i, month in enumerate(months):
            rate, quotes = values[i*2:i*2+2]
            if month > through and (rate, quotes) == ("n/a", "n/a"):
                continue
            if (month > through or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{4,5}", rate) or float(rate) <= 0
                    or not re.fullmatch(r"[1-9]|[12][0-9]|3[01]", quotes)):
                raise ValueError("Invalid average, quote count or coverage")
            data[month, code] = dict(code=code, currency=name, average_per_aud=rate, quotes=int(quotes))
    return data


def parse_page(page, year, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    summary = clean(page.split("</h1>", 1)[1].split('data-testid="date"', 1)[0])
    through, = re.findall(r"Updated to include monthly rates to (\w+ \d{4})\.", summary)
    through = datetime.strptime(through, "%B %Y").date()
    if (clean(title) != f"Monthly exchange rates for 1 July {year-1} to 30 June {year}"
            or updated > today or through >= updated.replace(day=1)
            or not page.rstrip().endswith("</html>") or 'rel="next"' in page):
        raise ValueError("Unexpected title, update date or paging")
    months = [date(year-1, i, 1) for i in range(7, 13)] + [date(year, i, 1) for i in range(1, 7)]
    quarters = [months[i:i+3] for i in range(0, months.index(through)+1, 3)]
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if len(tables) != page.count("<table") or len(tables) != len(quarters):
        raise ValueError("Incomplete ATO monthly tables")
    codes = [k for k in CURRENCIES if year == 2027 or k != "PGK"]
    data = {}
    for i, (table, group) in enumerate(zip(tables, reversed(quarters)), 1):
        data.update(quarter(table, i, group, codes, through))
    return data, dict(latest_data=through.strftime("%Y-%m"), updated=updated.isoformat(),
                      total=len(codes), complete=True, unit="Foreign currency units per AUD 1")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM from July 2025 to June 2027")
    parser.add_argument("currency", type=str.upper, choices=CURRENCIES)
    parser.add_argument("--json", action="store_true")
    url = BASE + "overview"
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", args.month):
            raise InputError("Supply the month as YYYY-MM")
        month = date.fromisoformat(args.month + "-01")
        year = month.year + int(month.month >= 7)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        if year not in (2026, 2027) or month >= today.replace(day=1):
            raise InputError("Use a completed month in 2025-26 or 2026-27")
        url = BASE + f"monthly-{year}-financial-year"
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        values, meta = parse_page(page, year, today)
        if (month, args.currency) not in values:
            raise InputError(f"Currency or month unavailable. This edition covers through {meta['latest_data']}.")
        meta.update(month=args.month, returned=1)
        return result_envelope([values[month, args.currency]], dict(provenance(url, OWNER, licence=TERMS), **meta))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO monthly exchange rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO monthly average | {month} | 1 of {total} currencies | {unit}".format(**info))
        print("{code} {currency} | {average_per_aud} | {quotes} quotes".format(**data["results"][0]))
        print("{source_url} | updated {updated} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
