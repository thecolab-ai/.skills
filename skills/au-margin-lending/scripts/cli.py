#!/usr/bin/env python3
"""Read Australian quarterly margin lending in Reserve Bank of Australia Table D10."""
import argparse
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
LICENCE = ("RBA Financial Data terms, section 5 (https://www.rba.gov.au/copyright/). "
           "CC BY 4.0 for covered APRA material. Other third-party terms apply.")
URL = f"https://{HOST}/statistics/tables/csv/d10-data.csv"
FIRST = "1999-Q2"
NOTE = ("Original quarterly data. Coverage changes over time. Through June 2019 margin calls are "
        "daily averages per 1,000 clients. From September 2019 the count is loans affected in the quarter.")
# Mnemonic, label, original unit, display unit, first and last published quarters.
SERIES = {
    "DMLMLT": ("Total", "$ million", "AUD million", FIRST, None),
    "DMLMLPF": ("Total; Protected financing", "$ million", "AUD million", FIRST, "2020-Q2"),
    "DMLACL": ("Aggregate credit limit", "$ million", "AUD million", "2000-Q3", None),
    "DMLVUS": ("Value of underlying security", "$ million", "AUD million", "2000-Q3", None),
    "DMLNCA": ("Number of client accounts", "'000", "thousand accounts", "2000-Q3", None),
    "DMLANMCC": ("Average number of margin calls per day", "per 1 000 clients",
                 "per 1,000 clients", "2000-Q3", "2019-Q2"),
    "DMLNLMC": ("Number of loans where margin calls were made over the quarter", "Number",
                "loans", "2019-Q3", None),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def header(rows):
    if next(rows, []) != ["D10 MARGIN LENDING"]:
        raise ValueError("Unexpected table")
    titles = ["Margin lending; " + s[0] for s in SERIES.values()]
    expected = {
        "Title": titles,
        "Description": [t + " – For series breaks see Series breaks" for t in titles],
        "Frequency": ["Quarterly"] * 7,
        "Type": ["Original"] * 7,
        "Units": [s[1] for s in SERIES.values()],
        "Source": ["APRA, RBA"] * 7,
    }
    for key, fields in expected.items():
        if next(rows, []) != [key, *fields]:
            raise ValueError(f"Changed D10 {key}")
    row = next(rows, [])
    if len(row) != 8 or row[0] != "Publication date" or len(set(row[1:])) != 1:
        raise ValueError("Inconsistent D10 publication date")
    if next(rows, []) != ["Mnemonic", *SERIES]:
        raise ValueError("Changed D10 series")
    return datetime.strptime(row[1], "%d-%b-%y").date()


def active(quarter):
    return [k for k, (_, _, _, start, end) in SERIES.items() if start <= quarter and (not end or quarter <= end)]


def parse(text, today):
    rows = (r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r)
    published = header(rows)
    if published > today:
        raise ValueError("Future publication")
    obs, skipped = {}, []
    previous = None
    for label, *cells in rows:
        day = datetime.strptime(label, "%d/%m/%Y").date()
        quarter = f"{day.year}-Q{day.month // 3}"
        if ((day.month, day.day) not in ((3, 31), (6, 30), (9, 30), (12, 31))
                or (previous is None and quarter != FIRST)
                or (previous and not 89 <= (day - previous).days <= 92)):
            raise ValueError("Missing or repeated quarter end")
        previous = day
        values = {}
        expected = active(quarter)
        # D10 omits trailing fields before their first observation.
        if len(cells) != list(SERIES).index(expected[-1]) + 1:
            skipped.append(dict(quarter=quarter, series_id="all", reason="wrong row length"))
        else:
            for key, value in zip(SERIES, cells):
                if key not in expected and not value:
                    continue
                if key in expected and re.fullmatch(r"[0-9]{1,9}", value):
                    values[key] = int(value)
                else:
                    skipped.append(dict(quarter=quarter, series_id=key, reason="unexpected or missing observation"))
        obs[quarter] = day, values
    if not previous or not 1 <= (published - previous).days <= 92:
        raise ValueError("Missing or unexpected latest quarter")
    return published, obs, skipped


def lookup(args):
    if args.quarter is not None and not re.fullmatch(r"[0-9]{4}-Q[1-4]", args.quarter):
        raise Invalid("Use YYYY-Q1 through YYYY-Q4")
    text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=200_000, same_page=True)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    published, obs, skipped = parse(text, today)
    latest = next(reversed(obs))
    quarter = args.quarter or latest
    if quarter not in obs:
        raise Invalid(f"Available quarters {FIRST} to {latest}")
    day, values = obs[quarter]
    if not values:
        raise ValueError("No verifiable margin lending figures for that quarter")
    results = [dict(series_id=k, title="Margin lending; " + SERIES[k][0], unit=SERIES[k][2], value=v)
               for k, v in values.items()]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=obs[latest][0].isoformat())
    meta.update(quarter=quarter, quarter_end=day.isoformat(), published=published.isoformat(),
                attribution=f"Source: RBA {published.year}, APRA (© Australian Prudential Regulation Authority 2024)",
                table="D10", returned=len(results), total_series=len(active(quarter)),
                available_quarters=len(obs), paging_complete=True, skipped_count=len(skipped),
                skipped=skipped, partial=bool(skipped), note=NOTE)
    if (today - published).days > 110:
        meta["note"] += " Warning: this RBA release may be out of date."
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--quarter", help="YYYY-Qn, default latest recorded quarter")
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
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify margin lending: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{attribution} | {table} ending {quarter_end} | published {published}".format(**meta))
        print(f"{meta['source_url']} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total_series']} series, full CSV read")
        print(meta["note"])
        if meta["partial"]:
            print("Partial file. Skipped", meta["skipped_count"])
            for gap in meta["skipped"]:
                print(gap["quarter"], gap["series_id"], gap["reason"])
        for row in data["results"]:
            print(row["series_id"], row["title"], row["value"], row["unit"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
