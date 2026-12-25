#!/usr/bin/env python3
"""Read national household finance ratios from Reserve Bank of Australia Table E2."""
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
URL = f"https://{HOST}/statistics/tables/csv/e2-data.csv"
OWNER = "Reserve Bank of Australia"
LICENCE = ("RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/). "
           "CC BY 4.0 for covered ABS statistics. Other third-party terms apply.")
TITLES = {
    "BHFDA": "Household debt to assets",
    "BHFHDHA": "Housing debt to housing assets",
    "BHFDDIT": "Household debt to income",
    "BHFDDIH": "Housing debt to income",
    "BHFDDIO": "Owner-occupier housing debt to income",
    "BHFADIT": "Household assets to income",
    "BHFHDI": "Housing assets to income",
    "BHFADIFA": "Household financial assets to income",
}
START = {"BHFDDIT": date(1988, 6, 30), "BHFADIFA": date(1988, 6, 30), "BHFDDIO": date(1990, 3, 31)}
NOTE = ("National aggregates. Income is annualised household disposable income before interest. "
        "Owner-occupier debt and income exclude unincorporated enterprises. "
        "Other debt and income measures include them.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def quarter(day):
    return f"{day.year}-Q{(day.month + 2) // 3}"


def values(day, cells, missing):
    if len(cells) != len(TITLES):
        raise ValueError("Incomplete E2 row")
    result = []
    for key, cell in zip(TITLES, cells):
        if not cell:
            if day >= START.get(key, date(1988, 9, 30)):
                missing.append(dict(quarter=quarter(day), series_id=key))
            result.append(None)
        elif re.fullmatch(r"[0-9]{1,6}\.[0-9]", cell):
            result.append(float(cell))
        else:
            raise ValueError(f"Missing or invalid {key} in {quarter(day)}")
    return result


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    if next(rows, []) != ["E2 HOUSEHOLD FINANCES – SELECTED RATIOS"]:
        raise ValueError("Unexpected RBA table")
    headers = {}
    for key in ("Title", "Description", "Frequency", "Type", "Units", "Source", "Publication date", "Series ID"):
        row = next(rows, [])
        if len(row) != 9 or row[0] != key or not all(row):
            raise ValueError(f"Missing E2 header {key}")
        headers[key] = row[1:]
    if (headers["Series ID"] != list(TITLES) or headers["Title"] != list(TITLES.values())
            or headers["Frequency"] != ["Quarterly"]*8 or headers["Units"] != ["Per cent"]*8
            or headers["Type"] != ["Original"]*4 + ["Seasonally adjusted"] + ["Original"]*3
            or headers["Source"] != ["ABS"]*4 + ["RBA"] + ["ABS"]*3
            or any("annualised household disposable income" not in v for v in headers["Description"][2:])):
        raise ValueError("Changed E2 series, units or adjustment basis")
    stamp, = set(headers["Publication date"])
    published = datetime.strptime(stamp, "%d-%b-%Y").date()
    if published > today:
        raise ValueError("Future E2 publication")
    missing = []
    observations = {}
    previous = None
    for label, *cells in rows:
        day = datetime.strptime(label, "%d/%m/%Y").date()
        if ((day.month, day.day) not in ((3, 31), (6, 30), (9, 30), (12, 31))
                or (previous and not 89 <= (day - previous).days <= 92)):
            raise ValueError("Missing or repeated E2 quarter")
        previous = day
        if not cells and (day < min(START.values()) or day >= published):
            continue
        if day >= published:
            raise ValueError("Data after publication")
        amounts = values(day, cells, missing)
        if all(v is None for v in amounts):
            raise ValueError(f"Empty E2 quarter {quarter(day)}")
        observations[quarter(day)] = (day, amounts)
    if not observations or next(iter(observations)) != quarter(min(START.values())):
        raise ValueError("Missing E2 observation history")
    latest = observations[next(reversed(observations))][0]
    if (published - latest).days > 92:
        raise ValueError("Missing latest E2 quarter")
    return headers, published, observations, missing


def lookup(args):
    if args.quarter is not None and not re.fullmatch(r"[0-9]{4}-Q[1-4]", args.quarter):
        raise Invalid("Use YYYY-Q1 through YYYY-Q4")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=12, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    headers, published, obs, missing = parse(text, today)
    latest = next(reversed(obs))
    period = args.quarter or latest
    if period not in obs:
        raise Invalid("No E2 observations for that quarter")
    day, amounts = obs[period]
    results = []
    for i, key in enumerate(TITLES):
        if args.series and key != args.series:
            continue
        results.append(dict(series_id=key, title=TITLES[key], description=headers["Description"][i],
                            source=headers["Source"][i], adjustment=headers["Type"][i], percent=amounts[i]))
    if all(r["percent"] is None for r in results):
        if dict(quarter=period, series_id=args.series) in missing:
            raise ValueError(f"Missing {args.series} observation in {period}")
        raise Invalid("No published observation for this series and quarter")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(quarter=period, quarter_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}, Australian Bureau of Statistics",
                returned=len(results), total_series=len(TITLES), paging_complete=True,
                available_quarters=len(obs), missing_count=len(missing), missing_observations=missing,
                partial=bool(missing) or any(r["percent"] is None for r in results), note=NOTE)
    if (today - published).days > 110:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--quarter", type=str.upper, help="YYYY-Qn, default latest observation")
    parser.add_argument("--series", type=str.upper, choices=TITLES)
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify E2: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | E2 {quarter} ending {quarter_end} | published {published}".format(**meta))
        print(f"{URL} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"])
        if meta["missing_count"]:
            print(f"Partial file: {meta['missing_count']} missing observations")
            for gap in meta["missing_observations"]:
                print(gap["quarter"], gap["series_id"], "unavailable")
        for row in data["results"]:
            value = "unavailable" if row["percent"] is None else f"{row['percent']}%"
            print(row["series_id"], row["title"], value, row["adjustment"], row["source"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
