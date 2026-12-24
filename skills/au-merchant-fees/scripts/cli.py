#!/usr/bin/env python3
"""Read Australian total merchant fee percentages from Reserve Bank of Australia Table C3."""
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
URL = f"https://{HOST}/statistics/tables/csv/c3-data.csv"
OWNER = "Reserve Bank of Australia"
LICENCE = ("RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/). "
           "Other third-party terms apply.")
BREAKS = URL.replace("-data", "-series-breaks")
NOTE = ("Average total merchant fees as a percentage of purchase value, original series. "
        "Scheme mix, pricing and coverage differ. Check series breaks before comparing quarters.")
TABLE = "C3 Average Merchant Fees for Debit, Credit and Charge Cards"
# ID, network filter and normalised heading for each TOTAL column.
SERIES = {
    "CMFCBMVT": ("combined", "Mastercard and Visa all cards"),
    "CMFBMVT": ("combined", "Mastercard and Visa debit"),
    "CMFVDT": ("visa", "Visa debit"),
    "CMFVDDDPT": ("visa", "Visa debit domestic cards: device present"),
    "CMFVDDDNPT": ("visa", "Visa debit domestic cards: device not present"),
    "CMFVDDT": ("visa", "Visa debit domestic cards"),
    "CMFMDT": ("mastercard", "Mastercard debit"),
    "CMFMDDDPT": ("mastercard", "Mastercard debit domestic cards: device present"),
    "CMFMDDDNPT": ("mastercard", "Mastercard debit domestic cards: device not present"),
    "CMFMDDT": ("mastercard", "Mastercard debit domestic cards"),
    "CMFEPT": ("eftpos", "eftpos debit"),
    "CMFEPDDPT": ("eftpos", "eftpos debit domestic cards: device present"),
    "CMFCMVT": ("combined", "Mastercard and Visa credit"),
    "CMFVCT": ("visa", "Visa credit"),
    "CMFVCDDPT": ("visa", "Visa credit domestic cards: device present"),
    "CMFVCDDNPT": ("visa", "Visa credit domestic cards: device not present"),
    "CMFVCDT": ("visa", "Visa credit domestic cards"),
    "CMFVCIT": ("visa", "Visa credit international cards"),
    "CMFMCT": ("mastercard", "Mastercard credit"),
    "CMFMCDDPT": ("mastercard", "Mastercard credit domestic cards: device present"),
    "CMFMCDDNPT": ("mastercard", "Mastercard credit domestic cards: device not present"),
    "CMFMCDT": ("mastercard", "Mastercard credit domestic cards"),
    "CMFMCIT": ("mastercard", "Mastercard credit international cards"),
    "CMFCAET": ("amex", "American Express credit"),
    "CMFAEDDPT": ("amex", "American Express credit domestic cards: device present"),
    "CMFAEDDNPT": ("amex", "American Express credit domestic cards: device not present"),
    "CMFAEDT": ("amex", "American Express credit domestic cards"),
    "CMFAEIT": ("amex", "American Express credit international cards"),
    "CMFCDCT": ("diners", "Diners Club credit"),
    "CMFDCDDPT": ("diners", "Diners Club credit domestic cards: device present"),
    "CMFDCDDNPT": ("diners", "Diners Club credit domestic cards: device not present"),
    "CMFDCDT": ("diners", "Diners Club credit domestic cards"),
    "CMFDCIT": ("diners", "Diners Club credit international cards"),
}
NETWORKS = sorted({v[0] for v in SERIES.values()})


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def quarter(day):
    return f"{day.year}-Q{(day.month + 2) // 3}"


def active(key, period):
    network = SERIES[key][0]
    if network == "combined":
        return period <= "2020-Q2" and (key == "CMFCBMVT" or period >= "2013-Q1")
    if network == "diners" and period > "2024-Q3":
        return False
    if key == "CMFEPDDPT":
        return period >= "2021-Q2"
    return key in ("CMFEPT", "CMFCAET", "CMFCDCT") or period >= "2020-Q3"


def header(rows):
    if next(rows, []) != [TABLE]:
        raise ValueError("Unexpected RBA table")
    headers = []
    for label in ("Title", "Description", "Frequency", "Type", "Units", "Source", "", "Series ID"):
        row = next(rows, [])
        if len(row) != 70 or row[0] != label:
            raise ValueError("Changed C3 header")
        headers.append(row[1:1+len(SERIES)])
    for key, fields in zip(SERIES, zip(*headers)):
        title, description, freq, kind, unit, source, _, code = fields
        title = " ".join(title.split()).replace("merchant fees for:", "merchant fees:")
        if (code != key or title != "TOTAL merchant fees: " + SERIES[key][1]
                or not description.startswith("Total merchant fees charged by acquirers")
                or (freq, kind, unit, source) != ("Quarterly", "Original", "Per cent", "RBA")):
            raise ValueError(f"Changed C3 series or basis at {key}")
    stamp, = set(headers[6])
    return datetime.strptime(stamp, "%d-%b-%Y").date()


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published = header(rows)
    if published > today:
        raise ValueError("Future C3 publication")
    obs, skipped = {}, []
    previous = None
    for row in rows:
        day = datetime.strptime(row[0], "%d/%m/%Y").date()
        if ((day.month, day.day) not in ((3, 31), (6, 30), (9, 30), (12, 31)) or day >= published
                or (previous and not 89 <= (day - previous).days <= 92)):
            raise ValueError("Invalid, missing or repeated C3 quarter")
        previous = day
        period = quarter(day)
        values = {}
        # The older rows omit seven trailing columns outside the TOTAL block.
        if len(row) != (63 if period <= "2020-Q2" else 70):
            skipped.append(dict(quarter=period, series_id="all", reason="changed row width"))
        else:
            for key, cell in zip(SERIES, row[1:]):
                if not cell and not active(key, period):
                    continue
                if not active(key, period) or not re.fullmatch(r"[0-9]\.[0-9]{2}", cell):
                    skipped.append(dict(quarter=period, series_id=key, reason="unexpected or missing observation"))
                else:
                    values[key] = float(cell)
        obs[period] = day, values
    if not obs or next(iter(obs)) != "2003-Q1" or (published - previous).days > 92:
        raise ValueError("Incomplete C3 history or missing latest quarter")
    return published, obs, skipped


def lookup(args):
    if args.quarter is not None and not re.fullmatch(r"[0-9]{4}-Q[1-4]", args.quarter):
        raise Invalid("Use YYYY-Q1 through YYYY-Q4")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=12, max_bytes=500_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, obs, skipped = parse(text, today)
    latest = next(reversed(obs))
    period = args.quarter or latest
    if period not in obs:
        raise Invalid("Quarter outside published history")
    day, amounts = obs[period]
    results = [dict(series_id=key, network=SERIES[key][0], title=SERIES[key][1], percent=value)
               for key, value in amounts.items() if not args.network or SERIES[key][0] == args.network]
    if not results:
        if any(s["quarter"] == period and (s["series_id"] == "all" or not args.network
               or SERIES[s["series_id"]][0] == args.network) for s in skipped):
            raise ValueError("No verifiable observations for selection")
        raise Invalid("No published series for that network and quarter")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(quarter=period, quarter_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}", series_breaks_url=BREAKS,
                returned=len(results), total_series=sum(active(k, period) for k in SERIES), paging_complete=True,
                available_quarters=len(obs), skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                note=NOTE, adjustment="Original", unit="Per cent of purchase value")
    if (today - published).days > 110:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--quarter", type=str.upper, help="YYYY-Qn, default latest observation")
    parser.add_argument("--network", type=str.lower, choices=NETWORKS)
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify C3: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | C3 {quarter} ending {quarter_end} | published {published}".format(**meta))
        print(f"{URL} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"], BREAKS)
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["quarter"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            print("{series_id} | {title} | {percent:.2f}%".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
