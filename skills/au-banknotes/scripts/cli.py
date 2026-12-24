#!/usr/bin/env python3
"""Read RBA banknotes on issue or detected Australian counterfeits by denomination."""
import argparse
import calendar
import csv
from datetime import date, datetime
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
URL = f"https://{HOST}/statistics/tables/csv/a6-data-from-1984.csv"
A7 = f"https://{HOST}/statistics/tables/csv/a7-data.csv"
TABLE = "A6 RESERVE BANK OF AUSTRALIA – BANKNOTES ON ISSUE BY DENOMINATION"
DETECTIONS = "A7 RESERVE BANK OF AUSTRALIA – DETECTED AUSTRALIAN COUNTERFEITS BY DENOMINATION"
NOTES = ("Banknotes on issue by value in AUD million, excluding coins. Discontinued series are omitted. "
         "Before July 2008 the observation is the last Wednesday. Figures are rounded.")
DETECTION_NOTE = ("Australian counterfeits detected in Australia during the quarter. Excludes seizures, foreign "
                  "counterfeits and genuine notes. Counts can be revised up. PPM is detections in the past year "
                  "per million genuine banknotes using the average number in circulation over that year.")
DENOMS = ["1", "2", "5", "10", "20", "50", "100"]
ISSUE_IDS = [f"ARBAB{d}M" for d in DENOMS] + ["ARBABTM"]
COUNT_IDS = [f"CRBAC{d.zfill(3)}B" for d in DENOMS[2:]] + ["CRBACTB"]
RATE_IDS = [s[:-1]+"PPMB" for s in COUNT_IDS]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows, quarterly):
    if next(rows, []) != [DETECTIONS if quarterly else TABLE]:
        raise ValueError("Unexpected RBA table")
    if quarterly:
        ids = COUNT_IDS + RATE_IDS
        units = ["Number"]*6 + ["PPM"]*6
        titles = [f"{d} counterfeits" for d in ["$"+n for n in DENOMS[2:]]+["All"]]
        titles += [t + " per million genuine banknotes" for t in titles]
        phrase = "Australian counterfeits detected in Australia, by number"
        descriptions = [f"{d} {phrase}" for d in ["$"+n for n in DENOMS[2:]]+["Total"]]
        descriptions += [f"Annual {d}{phrase}, per million genuine {d}banknotes"
                         for d in ["$"+n+" " for n in DENOMS[2:]]+[""]]
    else:
        ids, units = ISSUE_IDS, ["$ million"]*8
        titles = [f"{d} notes" for d in ["$"+n for n in DENOMS]] + ["All banknotes"]
        descriptions = [f"{d} banknotes on issue, by value" for d in ["$"+n for n in DENOMS]+["Total"]]
    expected = {"Title": titles, "Description": descriptions, "Frequency": ["Quarterly" if quarterly else "Monthly"]*len(ids),
                "Type": ["Original" if quarterly else "Month-end"]*len(ids), "Units": units, "Source": ["RBA"]*len(ids)}
    for label, values in expected.items():
        if next(rows, []) != [label, *values]:
            raise ValueError(f"Changed RBA series {label}")
    publication = next(rows, [])
    if (len(publication) != len(ids)+1 or publication[0] != "Publication date"
            or len(set(publication[1:])) != 1 or next(rows, []) != ["Series ID", *ids]):
        raise ValueError("Changed publication or series IDs")
    return datetime.strptime(publication[1], "%d-%b-%Y").date(), ids, units, titles


def period(day, quarterly):
    return f"{day.year}-Q{day.month//3}" if quarterly else day.isoformat()[:7]


def observation(year, month):
    day = date(year, month, calendar.monthrange(year, month)[1])
    if day < date(2008, 7, 1):
        day = day.replace(day=day.day - (day.weekday()-2) % 7)
    return day


def active(key, day):
    if key == "ARBAB1M":
        return day < date(1984, 5, 1)
    if key == "ARBAB2M":
        return day < date(1988, 6, 1)
    return key != "ARBAB100M" or day >= date(1984, 3, 1)


def parse(text, quarterly, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published, ids, units, titles = header(rows, quarterly)
    if published > today:
        raise ValueError("Future publication")
    expected = {}
    step = 3 if quarterly else 1
    for year in range(2003 if quarterly else 1984, published.year+1):
        for month in range(step, 13, step):
            day = date(year, month, calendar.monthrange(year, month)[1]) if quarterly else observation(year, month)
            if day <= published:
                expected[period(day, quarterly)] = day
    data, skipped = {}, []
    last = None
    for i, row in enumerate(rows, 10):
        last = None
        try:
            day = datetime.strptime(row[0], "%d-%b-%Y").date()
        except ValueError:
            skipped.append(f"Record {i} invalid date")
            continue
        key = period(day, quarterly)
        if expected.get(key) != day:
            skipped.append(f"Record {i} unexpected date {day}")
            continue
        last = key
        if key in data or len(row) != len(ids)+1:
            data[key] = {}
            skipped.append(f"{key} repeated or wrong column count")
            continue
        values = {}
        for series, unit, raw in zip(ids, units, row[1:]):
            if not active(series, day) and not raw:
                continue
            pattern = r"[0-9]{1,6}\.[0-9]" if unit == "PPM" else r"[0-9]{1,9}"
            if not active(series, day) or not re.fullmatch(pattern, raw):
                skipped.append(f"{key} {series} unexpected or missing value")
                continue
            values[series] = float(raw) if unit == "PPM" else int(raw)
        parts = COUNT_IDS if quarterly else [s for s in ISSUE_IDS if active(s, day)]
        if (all(s in values for s in parts)
                and abs(sum(values[s] for s in parts[:-1])-values[parts[-1]]) > (0 if quarterly else 4)):
            skipped.append(f"{key} inconsistent denomination total")
            for series in parts:
                del values[series]
        data[key] = values
    if not last or last != max(data) or (published - expected[last]).days > (190 if quarterly else 24):
        raise ValueError("Missing or stale final observation")
    skipped.extend(f"{k} missing period" for k in expected if k < last and k not in data)
    return published, ids, units, titles, expected, data, skipped


def lookup(args, url):
    quarterly = args.counterfeits
    pattern = r"[0-9]{4}-Q[1-4]" if quarterly else r"[0-9]{4}-(?:0[1-9]|1[0-2])"
    if args.period is not None and not re.fullmatch(pattern, args.period):
        raise Invalid("Use YYYY-Q1 through YYYY-Q4" if quarterly else "Use YYYY-MM")
    text = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, ids, units, titles, expected, data, skipped = parse(text, quarterly, today)
    latest = max(data)
    selected = args.period or latest
    if not min(expected) <= selected <= latest:
        raise Invalid(f"No observations. Available periods {min(expected)} to {latest}")
    if not data.get(selected):
        raise ValueError(f"Unverified observations for {selected}")
    records = []
    for series, unit, title in zip(ids, units, titles):
        if not active(series, expected[selected]):
            continue
        basis = {"PPM": "annual detections per million genuine notes", "Number": "quarterly detections",
                 "$ million": "AUD million"}[unit]
        records.append(dict(series_id=series, title=title, value=data[selected].get(series), unit=basis))
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=expected[latest].isoformat())
    meta.update(table=DETECTIONS if quarterly else TABLE, attribution=f"Source: RBA {published.year}",
                published=published.isoformat(), period=selected, observation_date=expected[selected].isoformat(),
                available_periods=sum(bool(values) for values in data.values()), returned=len(records),
                total_series=len(ids), paging_complete=True, partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, note=DETECTION_NOTE if quarterly else NOTES)
    if (today - published).days > (120 if quarterly else 45):
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(records, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--counterfeits", action="store_true", help="A7 quarterly detections and annual rates")
    parser.add_argument("--period", help="YYYY-MM for A6, YYYY-Qn for A7, default latest recorded")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = A7 if args.counterfeits else URL
        data = lookup(args, url)
    except (Invalid, ValueError, csv.Error, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify banknote data: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | {table} | {period} ({observation_date}) | published {published}".format(**meta))
        print("{source_url} | retrieved {retrieved_at} | {returned} of {total_series} series, full CSV read".format(**meta))
        print(meta["note"])
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(row["series_id"], row["title"], row["value"] if row["value"] is not None else "unknown", row["unit"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
