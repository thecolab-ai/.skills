#!/usr/bin/env python3
"""Read Australian monthly ATM withdrawals from Reserve Bank of Australia C4.1."""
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
URL = f"https://{HOST}/statistics/tables/csv/c4.1-data.csv"
TABLE = "C4.1 ATMs – Original Series"
FIRST = "1994-05"
IDS = ["CACWTN", "CACWTV", "CACWFN", "CACWFV", "CACWAUTN", "CACWAUTV", "CACWAON", "CACWAOV",
       "CACWAUCN", "CACWAUCV", "CACWAUFN", "CACWAUFV", "CACWTAWN", "CACWTAWV", "CACWTIDN", "CACWTIDV"]
START = [FIRST]*2 + ["2003-01"]*4 + ["2002-01"]*2 + ["2008-03"]*6 + ["2018-05"]*2
TITLES = [
    "Total number of cash withdrawals by debit cards",
    "Number of overseas cash withdrawals by debit cards",
    "Number of domestic cash withdrawals by debit cards",
    "Number of domestic cash withdrawals by debit cards: at own institution's ATMs",
    "Number of domestic cash withdrawals by credit and charge cards",
    "Number of cash withdrawals in Australia by overseas-issued cards",
    "Total number of cash withdrawals in Australia",
    "Number of cash withdrawals in Australia: at independent deployer ATMs",
]
NOTE = ("Original series from reporting institutions, subject to revision. ATM owner charges excluded. "
        "Series overlap. Debit totals include overseas withdrawals. Components may be incomplete before "
        "September 2006. Check reporting breaks before comparing periods.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def width(month):
    if month < "2002-01":
        return 3
    if month < "2008-03":
        return 9
    return 15 if month < "2018-05" else 19


def header(rows):
    if next(rows, []) != [TABLE]:
        raise ValueError("Unexpected ATM table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "", "Series ID"):
        row = next(rows, [])
        if len(row) != 19 or row[0] != key:
            raise ValueError("Changed ATM columns")
        headers[key] = row[1:]
    labels = [v for title in TITLES for v in (title, title.replace("number", "value").replace("Number", "Value"))]
    if (headers["Series ID"] != IDS + ["CABETN", "CABEIDN"] or headers["Title"][:16] != labels
            or headers["Units"][:16] != ["'000", "$ million"]*8 or headers["Type"][:16] != ["Original"]*16
            or headers["Frequency"][:16] != ["Monthly"]*16 or headers["Source"][:16] != ["RBA"]*16):
        raise ValueError("Changed withdrawal series, labels, units or adjustment basis")
    stamp, = set(headers[""])
    return datetime.strptime(stamp, "%d-%b-%Y").date(), labels


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published, labels = header(rows)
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
        if month in obs or len(row) != width(month):
            why = "repeated month" if month in obs else "wrong row length"
            skipped.append(dict(month=month, series_id="all", reason=why))
        else:
            for index, (key, start) in enumerate(zip(IDS, START), 1):
                value = row[index] if index < len(row) else ""
                if month < start and not value:
                    continue
                if month < start or not re.fullmatch(r"[0-9]{1,8}\.[0-9]", value):
                    skipped.append(dict(month=month, series_id=key, reason="unexpected or missing observation"))
                else:
                    values[key] = float(value)
        obs[month] = day, values
    if last_bad or not obs or (published - obs[max(obs)][0]).days > 60:
        raise ValueError("Missing or stale latest observation month")
    last = obs[max(obs)][0]
    invalid_months = {gap["month"] for gap in skipped}
    for year in range(1994, last.year+1):
        for number in range(1, 13):
            month = f"{year}-{number:02d}"
            if FIRST <= month <= last.isoformat()[:7] and month not in obs and month not in invalid_months:
                skipped.append(dict(month=month, series_id="all", reason="month missing"))
    return published, labels, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, labels, obs, skipped = parse(text, today)
    latest = max(obs)
    month = args.month or latest
    if not FIRST <= month <= latest:
        raise Invalid(f"No observations in that month. Available months {FIRST} to {latest}")
    if month not in obs or not obs[month][1]:
        raise ValueError("No verifiable observations for that month")
    day, values = obs[month]
    results = [dict(series_id=key, title=labels[i], value=values.get(key),
                    unit="AUD million" if i % 2 else "thousand withdrawals")
               for i, key in enumerate(IDS) if month >= START[i]]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(month=month, month_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}", series_breaks_url=URL.replace("-data", "-series-breaks"),
                table=TABLE, returned=len(results), total_series=len(IDS), paging_complete=True,
                available_months=sum(bool(values) for _, values in obs.values()), skipped_count=len(skipped),
                skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 50:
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify ATM series: "}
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
        print(meta["note"], meta["series_breaks_url"])
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["month"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            print(row["series_id"], row["title"], row["value"] if row["value"] is not None else "unknown", row["unit"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
