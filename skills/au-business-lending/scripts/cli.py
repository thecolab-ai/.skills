#!/usr/bin/env python3
"""Read Australian business finance by size and industry in Reserve Bank of Australia Table D14.1."""
import html
import unicodedata
import argparse
import calendar
import csv
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.rba.gov.au"
OWNER = "Reserve Bank of Australia"
LICENCE = ("RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/). "
           "CC BY 4.0 for covered APRA material. Other third-party terms apply.")
URL = f"https://{HOST}/statistics/tables/csv/d14.1-data.csv"
FIRST = "2019-07"
NOTE = ("Original monthly balances in AUD million. Reporting coverage and size definitions change over time. "
        "Two large-business series are unavailable for publication. Do not infer totals.")
INDUSTRIES = {
    "A": "Agriculture, forestry and fishing",
    "B": "Mining",
    "C": "Manufacturing",
    "D": "Electricity, gas, water and waste services",
    "E301": "Residential building construction",
    "E302": "Non-residential building construction",
    "EX": "Other construction",
    "F": "Wholesale trade",
    "G": "Retail trade",
    "H": "Accommodation and food services",
    "I": "Transport, postal and warehousing",
    "J": "Information media and telecommunications",
    "KXSF": "Financial and insurance, excluding selected financial businesses",
    "L": "Rental, hiring and real estate services",
    "M": "Professional, scientific and technical services",
    "N": "Administrative and support services",
    "O": "Public administration and safety",
    "P": "Education and training",
    "Q": "Health care and social assistance",
    "R": "Arts and recreation services",
    "S": "Other services",
}
SIZES = ("small", "medium", "large")
SERIES = {f"DLBO{size[0].upper()}I{code}": (industry, size)
          for code, industry in INDUSTRIES.items() for size in SIZES}
WITHHELD = {"DLBOLIO", "DLBOLIS"}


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


def header(rows):
    if next(rows, []) != ["D14.1 LENDING TO BUSINESS – BUSINESS FINANCE OUTSTANDING BY BUSINESS SIZE AND INDUSTRY"]:
        raise ValueError("Unexpected table")
    titles = ["Business; Outstanding; Total, excluding selected financial businesses"]
    titles += [f"Business; Outstanding; {size.title()} business; {industry}" for industry, size in SERIES.values()]
    expected = {
        "Title": titles,
        "Description": titles,
        "Frequency": ["Monthly"] * len(titles),
        "Type": ["Original"] * len(titles),
        "Units": ["$ million"] * len(titles),
        "Source": ["APRA, RBA"] * len(titles),
    }
    for key, fields in expected.items():
        if next(rows, []) != [key, *fields]:
            raise ValueError(f"Changed D14.1 {key}")
    row = next(rows, [])
    if len(row) != 1 + len(titles) or row[0] != "Publication date" or len(set(row[1:])) != 1:
        raise ValueError("Inconsistent D14.1 publication date")
    if next(rows, []) != ["Series ID", "DLBOTTXSF", *SERIES]:
        raise ValueError("Changed D14.1 series")
    return datetime.strptime(row[1], "%d-%b-%Y").date()


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published = header(rows)
    if published > today:
        raise ValueError("Future publication")
    obs, skipped = {}, []
    previous = None
    for row in rows:
        day = datetime.strptime(row[0], "%d/%m/%Y").date()
        month = day.isoformat()[:7]
        if (day.day != calendar.monthrange(day.year, day.month)[1]
                or (previous is None and month != FIRST)
                or (previous and day.replace(day=1) - timedelta(days=1) != previous)):
            raise ValueError("Missing or repeated month end")
        previous = day
        values = {}
        # Skip national total. The final unpublished cell is absent in the CSV.
        cells = row[2:]
        if len(cells) == len(SERIES) - 1:
            cells.append("")
        if len(cells) != len(SERIES) or any(v for k, v in zip(SERIES, cells) if k in WITHHELD):
            skipped.append(dict(month=month, series_id="all", reason="unexpected row layout"))
        else:
            for key, value in zip(SERIES, cells):
                if key in WITHHELD:
                    continue
                if re.fullmatch(r"[0-9]{1,9}", value):
                    values[key] = int(value)
                else:
                    skipped.append(dict(month=month, series_id=key, reason="unexpected or missing observation"))
        obs[month] = day, values
    if not previous or not 1 <= (published - previous).days <= 60:
        raise ValueError("Missing or unexpected latest month")
    return published, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    term = plain(args.industry)
    if args.industry is not None and not term:
        raise Invalid("Enter an industry name")
    selected = [k for k, (industry, size) in SERIES.items()
                if term in plain(industry) and (not args.size or size == args.size)]
    if not selected:
        raise Invalid("No matching industry. Omit --industry to list all.")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, obs, skipped = parse(text, today)
    latest = next(reversed(obs))
    month = args.month or latest
    if month not in obs:
        raise Invalid(f"Available months {FIRST} to {latest}")
    day, values = obs[month]
    if not values or not any(k in values or k in WITHHELD for k in selected):
        raise ValueError("No verifiable balances for this selection")
    results = [dict(series_id=k, industry=SERIES[k][0], size=SERIES[k][1],
                    aud_million=values.get(k), withheld=k in WITHHELD)
               for k in selected if k in values or k in WITHHELD]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(month=month, month_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}, APRA (© Australian Prudential Regulation Authority 2024)",
                table="D14.1", returned=len(results), total_series=len(selected),
                withheld_count=sum(r["withheld"] for r in results), available_months=len(obs),
                paging_complete=True, skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 50:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest recorded month")
    parser.add_argument("--industry", help="Case-insensitive substring of the published industry")
    parser.add_argument("--size", choices=SIZES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args)
    except (Invalid, ValueError, csv.Error, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify business lending: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | {table} ending {month_end} | published {published}".format(**meta))
        print(f"{meta['source_url']} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"])
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["month"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            amount = "unavailable for publication" if row["withheld"] else f'{row["aud_million"]} AUD million'
            print(row["series_id"], row["industry"], row["size"], amount, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
