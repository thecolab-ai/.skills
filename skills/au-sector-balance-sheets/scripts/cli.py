#!/usr/bin/env python3
"""Read quarterly aggregate balance sheets from Reserve Bank of Australia Table E1."""
import argparse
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
URL = f"https://{HOST}/statistics/tables/csv/e1-data.csv"
OWNER = "Reserve Bank of Australia"
LICENCE = "RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/) and ABS CC BY 4.0 for covered data"
TITLES = {
    "BSPNSHNFD": "Household dwellings",
    "BSPNSHNFO": "Household consumer durables",
    "BSPNSHNFT": "Household total non-financial assets",
    "BSPNSHUFAD": "Household deposits",
    "BSPNSHUFAR": "Household superannuation",
    "BSPNSHUFAS": "Household equities",
    "BSPNSHUFAO": "Household other financial assets",
    "BSPNSHUFAT": "Household total financial assets",
    "BSPNSHUA": "Household total assets",
    "BSPNSHUL": "Household total liabilities",
    "BSPNSHUNW": "Household net worth",
    "BSPNSHUDS": "Household dwelling stock",
    "BSPNSHUDSYP": "Year-ended household dwelling stock growth",
    "BSPNSPNFAD": "Business bank deposits",
    "BSPNSPNFAF": "Business foreign equities",
    "BSPNSPNFAO": "Business other financial assets",
    "BSPNSPNFAT": "Business total financial assets",
    "BSPNSPNLL": "Business loans",
    "BSPNSPNLB": "Business bills of exchange liabilities",
    "BSPNSPNLS": "Business equities liabilities",
    "BSPNSPNLD": "Business bonds liabilities",
    "BSPNSPNLO": "Business other liabilities",
    "BSPNSPNLT": "Business total liabilities",
}
FIRST = date(1988, 6, 30)
NOTE = ("Original quarterly national stocks. Households include unincorporated enterprises. Household asset "
        "totals use the RBA definition including consumer durables. Business means private non-financial "
        "corporations. Money is in current prices. Dwelling stock is in thousands and its growth is year-ended.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def quarter(day):
    return f"{day.year}-Q{(day.month + 2) // 3}"


def available(day, index):
    if index == 13:
        return day >= date(1989, 6, 30)
    return day > FIRST or index not in (1, 2, 3, 9, 11)


def values(day, cells, skipped):
    # One-based data positions, excluding the date.
    result = {}
    for i, (key, cell) in enumerate(zip(TITLES, cells), 1):
        if not available(day, i) and cell == "":
            continue
        pattern = {12: r"[0-9]{1,6}\.[0-9]", 13: r"-?[0-9]{1,3}\.[0-9]"}.get(i, r"[0-9]{1,7}")
        if not available(day, i) or not re.fullmatch(pattern, cell):
            skipped.append(f"{quarter(day)} {key} invalid or missing")
            continue
        result[i] = float(cell) if i in (12, 13) else int(cell)

    # Allow for rounding each balance independently to billions of dollars.
    inconsistent = set()
    for parts, total in [((1, 2), 3), ((4, 5, 6, 7), 8), ((3, 8), 9), ((10, 11), 9),
                         ((14, 15, 16), 17), ((18, 19, 20, 21, 22), 23)]:
        if total in result and all(c in result for c in parts):
            if abs(sum(result[c] for c in parts) - result[total]) > (len(parts)+1)/2:
                inconsistent.update((*parts, total))
    for i in sorted(inconsistent):
        skipped.append(f"{quarter(day)} {list(TITLES)[i-1]} inconsistent total or component")
        del result[i]
    return result


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    if next(rows, []) != ["E1 HOUSEHOLD AND BUSINESS BALANCE SHEETS"]:
        raise ValueError("Unexpected RBA table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 24 or row[0] != key or not all(row):
            raise ValueError(f"Missing E1 header {key}")
        headers[key] = row[1:]
    if (headers["Series ID"] != list(TITLES) or headers["Title"] != list(TITLES.values())
            or headers["Frequency"] != ["Quarterly"]*23 or headers["Type"] != ["Original"]*23
            or headers["Units"] != ["$ billion"]*11 + ["'000", "Per cent"] + ["$ billion"]*10
            or headers["Source"] != ["ABS"]*11 + ["ABS/RBA"]*2 + ["ABS"]*10):
        raise ValueError("Changed E1 series, units or adjustment basis")
    for i, description in enumerate(headers["Description"], 1):
        prefix = "Household sector;" if i <= 13 else "Private non-financial corporations;"
        if ("\ufffd" in description or not description.startswith(prefix)
                or i not in (12, 13) and not description.endswith("Current prices")
                or i in (12, 13) and "Total stock of dwellings" not in description
                or i == 13 and "Year-ended change" not in description):
            raise ValueError("Changed sector, price or dwelling stock definition")
    stamp, = set(headers["Publication date"])
    published = datetime.strptime(stamp, "%d-%b-%Y").date()
    if published > today:
        raise ValueError("Future E1 publication")
    observations, skipped = {}, []
    for line, (label, *cells) in enumerate(rows, 10):
        try:
            day = datetime.strptime(label, "%d/%m/%Y").date()
        except ValueError:
            skipped.append(f"Record {line} invalid date")
            continue
        if not cells and day >= published:
            continue  # RBA includes date-only future placeholders.
        if day >= published:
            raise ValueError("Observed data after publication")
        if day < FIRST or (day.month, day.day) not in ((3, 31), (6, 30), (9, 30), (12, 31)):
            skipped.append(f"Record {line} invalid quarter end {day}")
            continue
        key = quarter(day)
        if key in observations or len(cells) != len(TITLES):
            skipped.append(f"{key} duplicate or wrong row length")
            observations[key] = day, {}
        else:
            observations[key] = day, values(day, cells, skipped)
    if not observations or (published - observations[max(observations)][0]).days > 100:
        raise ValueError("Missing or stale latest observation quarter")
    for year in range(FIRST.year, published.year+1):
        for number in range(1, 5):
            key = f"{year}-Q{number}"
            if quarter(FIRST) <= key <= max(observations) and key not in observations:
                skipped.append(key + " missing quarter")
    return headers, published, observations, skipped


def lookup(args):
    if args.quarter is not None and not re.fullmatch(r"[0-9]{4}-Q[1-4]", args.quarter):
        raise Invalid("Use YYYY-Q1 through YYYY-Q4")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    headers, published, obs, skipped = parse(text, today)
    latest = max(obs)
    period = args.quarter or latest
    if not quarter(FIRST) <= period <= latest:
        raise Invalid(f"No E1 observations outside {quarter(FIRST)} through {latest}")
    if period not in obs or not obs[period][1]:
        raise ValueError(f"No verifiable data for {period}")
    day, amounts = obs[period]
    results = []
    for i, key in enumerate(TITLES, 1):
        sector = "household" if i <= 13 else "business"
        if args.sector and args.sector != sector:
            continue
        unit = {12: "thousand dwellings", 13: "per cent year-ended"}.get(i, "AUD billion")
        results.append(dict(series_id=key, title=TITLES[key], description=headers["Description"][i-1],
                            source=headers["Source"][i-1], sector=sector, adjustment="Original",
                            value=amounts.get(i), unit=unit, series_started=available(day, i)))
    if all(r["value"] is None for r in results):
        raise ValueError("No verifiable data for selected sector")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(quarter=period, quarter_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}, Australian Bureau of Statistics",
                returned=len(results), total_series=len(TITLES), paging_complete=True,
                available_quarters=sum(bool(v) for _, v in obs.values()), skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped) or any(r["value"] is None for r in results), note=NOTE)
    if (today - published).days > 110:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--quarter", type=str.upper, help="YYYY-Qn, default latest observation")
    parser.add_argument("--sector", choices=("household", "business"))
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (Invalid, ValueError, csv.Error, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify E1: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | E1 {quarter} ending {quarter_end} | published {published}".format(**meta))
        print(f"{URL} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            value = row["value"]
            if value is None:
                value = "unknown" if row["series_started"] else "before series start"
            print(row["series_id"], row["title"], value, row["unit"], row["source"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
