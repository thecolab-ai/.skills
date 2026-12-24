#!/usr/bin/env python3
"""Read Australian monthly business finance outstanding by industry from RBA D14.1."""
import html
import unicodedata
import argparse
import calendar
import csv
from datetime import datetime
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
LICENCE = "RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/)"
URL = f"https://{HOST}/statistics/tables/csv/d14.1-data.csv"
BOOK = f"https://{HOST}/statistics/tables/xls/d14-1-hist.xlsx"
TABLE = "D14.1 LENDING TO BUSINESS – BUSINESS FINANCE OUTSTANDING BY BUSINESS SIZE AND INDUSTRY"
FIRST = "2019-07"
TOTAL = "DLBOTTXSF"
SIZES = ("Small", "Medium", "Large")
UNPUBLISHED = {"DLBOLIO", "DLBOLIS"}
NOTE = ("Original series. Banks and registered financial corporations with at least AUD 2 billion of "
        "business credit. Resident non-related business loans, finance leases and bill acceptances. "
        "Excludes reverse repos. Reporting breaks are unadjusted. Do not sum industries to infer the total.")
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
    if next(rows, []) != [TABLE]:
        raise ValueError("Unexpected business finance table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 2 + len(INDUSTRIES)*3 or row[0] != key:
            raise ValueError("Changed business finance columns")
        headers[key] = row[1:]
    ids = [TOTAL]
    labels = ["Business; Outstanding; Total, excluding selected financial businesses"]
    for code, name in INDUSTRIES.items():
        for size in SIZES:
            ids.append(f"DLBO{size[0]}I{code}")
            labels.append(f"Business; Outstanding; {size} business; {name}")
    if (headers["Series ID"] != ids or headers["Title"] != labels or headers["Description"] != labels
            or set(headers["Units"]) != {"$ million"} or set(headers["Type"]) != {"Original"}
            or set(headers["Frequency"]) != {"Monthly"} or set(headers["Source"]) != {"APRA, RBA"}):
        raise ValueError("Changed series, labels, units or adjustment basis")
    stamp, = set(headers["Publication date"])
    return datetime.strptime(stamp, "%d-%b-%Y").date(), ids


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published, ids = header(rows)
    if published > today:
        raise ValueError("Future publication")
    obs, skipped = {}, []
    last_bad = False
    for line, row in enumerate(rows, 10):
        last_bad = True
        try:
            day = datetime.strptime(row[0], "%d/%m/%Y").date()
        except ValueError:
            skipped.append(dict(month=f"record {line}", series_id="all", reason="invalid date"))
            continue
        month = day.isoformat()[:7]
        if day.day != calendar.monthrange(day.year, day.month)[1] or day >= published or month < FIRST:
            skipped.append(dict(month=month, series_id="all", reason=f"invalid observation date {day}"))
            continue
        last_bad = False
        values = {}
        if month in obs or len(row) not in (len(ids), len(ids)+1):
            why = "repeated month" if month in obs else "wrong row length"
            skipped.append(dict(month=month, series_id="all", reason=why))
        else:
            # The last unpublished field may lack a trailing delimiter.
            for key, value in zip(ids, row[1:] + [""]):
                if key in UNPUBLISHED and not value:
                    continue
                if key in UNPUBLISHED or not re.fullmatch(r"[0-9]{1,9}", value):
                    skipped.append(dict(month=month, series_id=key, reason="unexpected or missing observation"))
                else:
                    values[key] = int(value)
        obs[month] = day, values
    if last_bad or not obs or (published - obs[max(obs)][0]).days > 60:
        raise ValueError("Missing or stale latest observation month")
    last = obs[max(obs)][0]
    for year in range(2019, last.year+1):
        for number in range(1, 13):
            month = f"{year}-{number:02d}"
            if FIRST <= month <= last.isoformat()[:7] and month not in obs:
                skipped.append(dict(month=month, series_id="all", reason="month missing"))
    return published, ids, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    term = plain(args.industry)
    if args.industry is not None and not term:
        raise Invalid("Provide an industry or omit --industry")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, ids, obs, skipped = parse(text, today)
    latest = max(obs)
    month = args.month or latest
    if not FIRST <= month <= latest:
        raise Invalid(f"No observations in that month. Available months {FIRST} to {latest}")
    if month not in obs or not obs[month][1]:
        raise ValueError("No verifiable observations for that month")
    day, values = obs[month]
    results, unavailable = [], []
    for i, name in enumerate(INDUSTRIES.values()):
        if term not in plain(name):
            continue
        figures = {}
        for j, size in enumerate(SIZES):
            key = ids[1+3*i+j]
            figures[size.lower()] = dict(series_id=key, aud_million=values.get(key))
            if key in UNPUBLISHED:
                unavailable.append(key)
        results.append(dict(industry=name, **figures))
    if not results:
        raise Invalid("No matching industry. Omit --industry for published names.")
    if not any(row[s.lower()]["aud_million"] is not None for row in results for s in SIZES):
        raise ValueError("No verifiable amounts for the requested industries")
    if month < "2023-04":
        coverage = "Total excludes selected financial businesses. Common pre-April 2023 size definitions."
    elif month < "2024-06":
        coverage = "Total excludes all financial businesses. Mixed size definitions during the APS 112/113 transition."
    else:
        coverage = "Total excludes all financial businesses. Business sizes follow APRA APS 112 and APS 113."
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(month=month, month_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}, © Australian Prudential Regulation Authority 2024", notes_url=BOOK, coverage=coverage,
                national_total=dict(series_id=TOTAL, aud_million=values.get(TOTAL)), table=TABLE,
                returned=len(results), total_industries=len(INDUSTRIES), paging_complete=True,
                available_months=sum(bool(v) for _, v in obs.values()), skipped_count=len(skipped),
                skipped=skipped, unpublished=unavailable, partial=bool(skipped or unavailable), note=NOTE)
    if (today - published).days > 50:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest recorded month")
    parser.add_argument("--industry", help="Part of the published industry name")
    parser.add_argument("--json", action="store_true")
    url = URL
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify business finance: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | {table} ending {month_end} | published {published}".format(**meta))
        print("{source_url} | retrieved {retrieved_at} | {returned} of {total_industries} industries".format(**meta))
        print("AUD million. National total", TOTAL, meta["national_total"]["aud_million"]
              if meta["national_total"]["aud_million"] is not None else "unknown")
        print(meta["coverage"], meta["note"], meta["notes_url"])
        if meta["partial"]:
            print("Partial. Unpublished:", meta["unpublished"], "Skipped:", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["month"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            print(row["industry"])
            for size in SIZES:
                value = row[size.lower()]
                missing = "unpublished" if value["series_id"] in UNPUBLISHED else "unknown"
                print(" ", size, value["series_id"], value["aud_million"] if value["aud_million"] is not None else missing)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
