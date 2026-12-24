#!/usr/bin/env python3
"""Read Australian official reserve holdings from RBA A4."""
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
LICENCE = "RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/)"
URL = "https://www.rba.gov.au/statistics/tables/csv/a4-data.csv"
BOOK = "https://www.rba.gov.au/statistics/tables/xls/a04hist.xlsx"
FIRST = "1969-07"
USD_START = "1976-07"
TABLE = "A4  RESERVE BANK OF AUSTRALIA – FOREIGN EXCHANGE TRANSACTIONS AND HOLDINGS OF OFFICIAL RESERVE ASSETS"
SERIES = {
    8: ("ARFXORORA", "Official reserve assets (Total)", "$ million"),
    14: ("ARFXORCOFX", "Official reserve assets (FX)", "$ million"),
    15: ("ARFXORCOG", "Official reserve assets (Gold)", "$ million"),
    16: ("ARFXORCOO", "Official reserve assets (Other)", "$ million"),
    17: ("ARFXORTH", "Official reserve assets (Total, USD equivalent)", "US$ million"),
}
NOTE = ("Original month-end holdings. Values in millions, not quantities or transaction flows. "
        "Use the printed total as components can differ due to rounding. Other includes SDRs "
        "and the IMF reserve position. Coverage changed in June 2009, January 2015 and October 2022. "
        "The series can be revised.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows):
    if next(rows, []) != [TABLE]:
        raise ValueError("Unexpected reserve assets table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 18 or row[0] != key:
            raise ValueError("Changed A4 columns")
        headers[key] = row
    if len(set(headers["Series ID"])) != 18:
        raise ValueError("Duplicate series")
    for index, (key, name, unit) in SERIES.items():
        fields = ("Series ID", "Title", "Units", "Source", "Type", "Frequency")
        if [headers[field][index] for field in fields] != [key, name, unit, "RBA", "Original, month-end", "Monthly"]:
            raise ValueError("Changed reserve series or units")
    stamp, = {headers["Publication date"][i] for i in SERIES}
    return datetime.strptime(stamp, "%d-%b-%Y").date()


def end_date(day):
    end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    if day.isoformat()[:7] < "2014-08":
        return end
    end -= timedelta(days=max(0, end.weekday()-4))
    # The March observations preceded the Easter weekend in these years.
    if end.isoformat() in ("2018-03-30", "2024-03-29"):
        end -= timedelta(days=1)
    return end


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published = header(rows)
    if published > today:
        raise ValueError("Future publication")
    latest = (published.replace(day=1) - timedelta(days=1)).isoformat()[:7]
    obs, skipped = {}, []
    for line, row in enumerate(rows, 10):
        try:
            day = datetime.strptime(row[0], "%d/%m/%Y").date()
        except ValueError:
            skipped.append(f"Record {line} invalid date")
            continue
        month = day.isoformat()[:7]
        if day != end_date(day) or not FIRST <= month <= latest:
            skipped.append(f"Unexpected date {day}")
            continue
        values = {}
        if month in obs or (len(row) != 18 and not (month < USD_START and len(row) == 17)):
            skipped.append(month + " duplicate or wrong width")
        else:
            for index, (key, _, _) in SERIES.items():
                raw = row[index] if index < len(row) else ""
                if index == 17 and month < USD_START:
                    if raw:
                        skipped.append(month + " unexpected early USD series")
                    continue
                if re.fullmatch(r"[0-9]{1,9}\.00", raw):
                    values[key] = int(raw[:-3])
                else:
                    skipped.append(f"{month} {key} missing or invalid")
            aud = [values.get(SERIES[i][0]) for i in (8, 14, 15, 16)]
            if None not in aud and abs(aud[0] - sum(aud[1:])) > 2:
                skipped.append(month + " inconsistent AUD total and components")
                values = {k: v for k, v in values.items() if k == SERIES[17][0]}
        obs[month] = day, values
    if not obs or latest not in obs:
        raise ValueError("Missing previous month's reserve assets")
    for year in range(1969, published.year + 1):
        for number in range(1, 13):
            month = f"{year}-{number:02d}"
            if FIRST <= month <= latest and month not in obs:
                skipped.append(month + " missing month")
    return published, obs, skipped


def lookup(args):
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, obs, skipped = parse(text, today)
    latest = max(obs)
    month = args.month or latest
    if not FIRST <= month <= latest:
        raise Invalid(f"Available months {FIRST} to {latest}")
    if month not in obs or not obs[month][1]:
        raise ValueError("No verifiable observations for that month")
    day, values = obs[month]
    results = [dict(series_id=key, title=name, currency="USD" if unit.startswith("US") else "AUD",
                    millions=values[key]) for key, name, unit in SERIES.values() if key in values]
    unavailable = ["ARFXORTH unavailable before July 1976"] if month < USD_START else []
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(attribution=f"Source: RBA {published.year}", notes_url=BOOK, published=published.isoformat(), observation_date=day.isoformat(),
                first_month=FIRST, available_months=len(obs), returned=len(results), total_series=len(SERIES),
                partial=bool(skipped or unavailable), skipped=skipped, skipped_count=len(skipped),
                unavailable=unavailable, paging_complete=True, note=NOTE)
    if (today - published).days > 50:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def display(result):
    m = result["meta"]
    print(m["attribution"], LICENCE, URL, sep="\n")
    print("Observed {observation_date} | published {published} | retrieved {retrieved_at} | "
          "{returned} of {total_series} series | {available_months} months".format(**m))
    print(m["note"], BOOK)
    if m["partial"]:
        print("Partial. Unknown:", *m["unavailable"], *m["skipped"])
    for row in result["results"]:
        print("{title} | {series_id} | {currency} {millions} million".format(**row))


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify reserve assets: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
