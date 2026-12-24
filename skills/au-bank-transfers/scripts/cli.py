#!/usr/bin/env python3
"""Read Australian direct entry and NPP statistics in Reserve Bank of Australia Table C6.1."""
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
URL = f"https://{HOST}/statistics/tables/csv/c6.1-data.csv"
FIRST = "2002-01"
NOTE = ("Original monthly figures. Counts in thousands, values in AUD millions. "
        "Payment categories overlap. Do not add components to totals or PayID to other NPP measures.")
# RBA series stems with paired number and value columns.
GROUPS = {
    "CCDEPDEPCT": ("credit transfers", FIRST),
    "CCDEPDEPDT": ("debit transfers", FIRST),
    "CCDEPDEPT": ("direct entry payments", FIRST),
    "CCDEPNPPT": ("NPP payments", "2018-02"),
    "CCDEPNPPBT": ("NPP basic single credit transfers", "2018-02"),
    "CCDEPNPPO": ("NPP overlay transactions: X2P1 Service", "2018-02"),
    "CCDEPNPPPI": ("payments made to a PayID", "2023-02"),
    "CCDEPNPPPT": ("PayTo transactions", "2023-02"),
}
SERIES = {}
for stem, (label, start) in GROUPS.items():
    for suffix, measure, unit in (("N", "Number", "thousand payments"), ("V", "Value", "AUD million")):
        prefix = "Total " + measure.lower() if label in ("direct entry payments", "NPP payments") else measure
        SERIES[stem + suffix] = (f"{prefix} of {label}", unit, start)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows):
    if next(rows, []) != ["C6.1 Direct Entry and NPP – Original Series"]:
        raise ValueError("Unexpected table")
    titles = [s[0] for s in SERIES.values()]
    descriptions = [t.replace("NPP payments", "New Payments Platform payments")
                     .replace("NPP overlay transactions: X2P1 Service", "NPP X2P1 overlay transactions")
                     + "; for series breaks, see 'Series breaks'" for t in titles]
    expected = {
        "Title": titles,
        "Description": descriptions,
        "Frequency": ["Monthly"] * len(SERIES),
        "Type": ["Original"] * len(SERIES),
        "Units": ["'000", "$ million"] * len(GROUPS),
        "Source": ["RBA"] * len(SERIES),
    }
    for key, fields in expected.items():
        if next(rows, []) != [key, *fields]:
            raise ValueError(f"Changed C6.1 {key}")
    row = next(rows, [])
    if len(row) != 1 + len(SERIES) or row[0] != "" or len(set(row[1:])) != 1:
        raise ValueError("Inconsistent C6.1 publication date")
    if next(rows, []) != ["Series ID", *SERIES]:
        raise ValueError("Changed C6.1 series")
    return datetime.strptime(row[1], "%d-%b-%Y").date()


def width(month):
    return sum(month >= start for _, _, start in SERIES.values())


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
        if len(row) != 1 + width(month):
            skipped.append(dict(month=month, series_id="all", reason="wrong row length"))
        else:
            for key, value in zip(SERIES, row[1:]):
                if re.fullmatch(r"[0-9]{1,8}\.[0-9]", value):
                    values[key] = float(value)
                else:
                    skipped.append(dict(month=month, series_id=key, reason="unexpected or missing observation"))
        obs[month] = day, values
    if not previous or not 1 <= (published - previous).days <= 60:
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
        raise ValueError("No verifiable payment data for that month")
    results = [dict(series_id=k, title=SERIES[k][0], unit=SERIES[k][1], value=v) for k, v in values.items()]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(month=month, month_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}", table="C6.1", returned=len(results),
                total_series=width(month), available_months=len(obs), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 50:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest recorded month")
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify bank transfers: "}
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
            print(row["series_id"], row["title"], row["value"], row["unit"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
