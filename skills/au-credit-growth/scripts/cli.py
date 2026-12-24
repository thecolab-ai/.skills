#!/usr/bin/env python3
"""Read Australian credit growth rates in Reserve Bank of Australia Table D1."""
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
           "Other third-party terms apply.")
URL = f"https://{HOST}/statistics/tables/csv/d1-data.csv"
FIRST = "1976-09"
NOTE = ("Seasonally and break adjusted, including securitisations. Monthly and 12-month growth in per cent. "
        "Business and total series have different coverage. Do not combine them.")
# D1 series stems, exact credit labels and first nonblank monthly and annual observations.
GROUPS = [
    ("DGFACH", "Housing", "1976-09", "1977-08"),
    ("DGFACOH", "Owner-occupier housing", "1990-02", "1991-01"),
    ("DGFACIH", "Investor housing", "1990-02", "1991-01"),
    ("DGFACOP", "Other personal", "1976-10", "1977-09"),
    ("DGFACBNF", "Non-financial Business", "2003-05", "2004-04"),
    ("DGFACB", "Business", "1976-10", "1977-09"),
    ("DGFACBNW", "Business including select financial businesses", "2019-08", "2020-07"),
    ("DGFACNF", "Total excluding financial businesses", "2003-05", "2004-04"),
    ("DGFAC", "Total", "1976-10", "1977-09"),
    ("DGFACNW", "Total including select financial businesses", "2019-08", "2020-07"),
]
SERIES = {}
for stem, label, monthly, annual in GROUPS:
    end = "2019-06" if stem in ("DGFACB", "DGFAC") else None
    SERIES[stem + "M"] = (f"Credit; {label}; Monthly growth", monthly, end)
    SERIES[stem + "12"] = (f"Credit; {label}; 12-month ended growth", annual, end)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows):
    if next(rows, []) != ["D1 GROWTH IN SELECTED FINANCIAL AGGREGATES"]:
        raise ValueError("Unexpected table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 25 or row[0] != key:
            raise ValueError("Changed D1 header")
        headers[key] = row[1:]
    if headers["Series ID"] != [*SERIES, "DGFAM3M", "DGFAM312", "DGFABMM", "DGFABM12"]:
        raise ValueError("Changed series IDs")
    for i, (title, _, _) in enumerate(SERIES.values()):
        if (headers["Title"][i] != title or headers["Description"][i] != title + " – Includes securitisations"
                or headers["Frequency"][i] != "Monthly" or headers["Type"][i] != "Seasonally adjusted"
                or headers["Units"][i] != "Per cent" or headers["Source"][i] != "RBA"):
            raise ValueError("Changed credit series definition or unit")
    stamp, = set(headers["Publication date"])
    return datetime.strptime(stamp, "%d-%b-%Y").date()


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
        # The final broad money column is absent for the earliest months.
        if len(row) != (24 if month < "1977-08" else 25):
            skipped.append(dict(month=month, series_id="all", reason="wrong row length"))
        else:
            for i, (key, (_, start, end)) in enumerate(SERIES.items(), 1):
                value = row[i]
                active = month >= start and (end is None or month <= end)
                if not active and not value:
                    continue
                if active and re.fullmatch(r"-?[0-9]{1,3}\.[0-9]", value):
                    values[key] = float(value)
                else:
                    skipped.append(dict(month=month, series_id=key, reason="unexpected or missing observation"))
        obs[month] = day, values
    if previous != published.replace(day=1) - timedelta(days=1):
        raise ValueError("Missing or unexpected latest month")
    return published, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, obs, skipped = parse(text, today)
    latest = next(reversed(obs))
    month = args.month or latest
    if month not in obs:
        raise Invalid(f"Available months {FIRST} to {latest}")
    day, values = obs[month]
    if not values:
        raise ValueError("No verifiable credit growth rates for that month")
    results = [dict(series_id=key, title=SERIES[key][0], percent=value) for key, value in values.items()]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    total = sum(month >= start and (end is None or month <= end) for _, start, end in SERIES.values())
    meta.update(month=month, month_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}", table="D1", returned=len(results),
                total_series=total, available_months=len(obs), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 45:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest recorded month")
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify credit growth: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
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
            print(row["series_id"], row["title"], str(row["percent"]) + "%", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
