#!/usr/bin/env python3
"""Read monthly Australian personal and commercial card balances and series breaks."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.rba.gov.au/statistics/tables/csv/"
PUBLISHER = "Reserve Bank of Australia"
TERMS = "RBA Copyright and Disclaimer Notice §§3–5 https://www.rba.gov.au/copyright/"
URL = BASE + "c1.2-data.csv"
BREAKS = BASE + "c1.2-series-breaks.csv"
TITLE = "C1.2 Credit and Charge Cards – Original Series – Personal and Commercial Cards"
FIELDS = {
    "NA": ("Number of accounts", "accounts_thousands"),
    "NAA": ("Number of active accounts", "active_accounts_thousands"),
    "NC": ("Number of cards on issue", "cards_on_issue_thousands"),
    "R": ("Repayments", "repayments_aud_million"),
    "BAI": ("Balances accruing interest", "accruing_interest_aud_million"),
    "BT": ("Total balances", "total_balances_aud_million"),
    "CL": ("Credit limits", "credit_limits_aud_million"),
}
SCOPE = ("Larger Australian issuers, credit and charge cards, original data subject to revision. "
         "Interest-accruing balances include penalty-fee balances from March 2008. "
         "Series breaks are table-wide notices for the chosen month. Smaller breaks may be unlisted.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_rows(text):
    return [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r]


def balances(text, requested, today):
    rows = read_rows(text)
    if len(rows) < 11 or rows[0] != [TITLE] or any(len(r) != 39 for r in rows[1:]):
        raise ValueError("Missing or incomplete C1.2 table")
    headers = {r[0]: r for r in rows[1:9]}
    if set(headers) != {"Title", "Description", "Frequency", "Type", "Units", "Source", "", "Series ID"}:
        raise ValueError("Changed C1.2 headers")
    stamp, = set(headers[""][1:])
    dated = datetime.strptime(stamp, "%d-%b-%Y").date()
    if dated > today:
        raise ValueError(f"Future C1.2 table date {dated}")
    months = {}
    previous = None
    for row in rows[9:]:
        day = datetime.strptime(row[0], "%d/%m/%Y").date()
        if (day + timedelta(days=1)).day != 1 or previous and day.replace(day=1) != previous + timedelta(days=1):
            raise ValueError("Inconsistent sequence of C1.2 dates")
        months[day.strftime("%Y-%m")] = row
        previous = day
    if not 0 < (dated - previous).days <= 60:
        raise ValueError("Last month inconsistent with C1.2 date")
    latest = next(reversed(months))
    month = requested or latest
    if month not in months:
        raise InputError(f"Month unavailable. File covers {next(iter(months))} through {latest}")
    results = []
    ids = headers["Series ID"]
    for category, suffix in (("personal", "P"), ("commercial", "CO")):
        record = dict(category=category, month=month, series_ids={})
        for code, (label, key) in FIELDS.items():
            series = "CCCCS" + code + suffix
            if ids.count(series) != 1:
                raise ValueError(f"Missing or duplicate {series}")
            i = ids.index(series)
            expected = {"Title": f"{label}: {category} cards", "Type": "Original", "Frequency": "Monthly",
                        "Source": "RBA", "Units": "'000" if key.endswith("_thousands") else "$ million"}
            if (any(headers[name][i] != value for name, value in expected.items())
                    or "sourced from LARGER Australian card issuers" not in headers["Description"][i]):
                raise ValueError(f"Changed definition for {series}")
            value = months[month][i]
            if not re.fullmatch(r"[0-9]+\.[0-9]", value):
                raise ValueError(f"Unknown value for {series}")
            record[key] = value
            record["series_ids"][key] = series
        results.append(record)
    return results, dict(latest_data=latest, table_date=dated.isoformat(), first_month=next(iter(months)),
                         period_count=len(months), total=2, returned=2, paging_complete=True,
                         scope=SCOPE + (" Warning: this RBA release may be out of date." if (today - dated).days > 45 else ""), attribution=f"Source: RBA {dated.year}")


def breaks(text, month, today):
    rows = read_rows(text)
    if (len(rows) < 8 or rows[0] != [TITLE + " – Breaks in Series"]
            or rows[6] != ["Date", "Break type", "Series title", "", "Details"]):
        raise ValueError("Unrecognised C1.2 series breaks")
    selected = []
    previous = None
    for stamp, kind, title, spacer, detail in rows[7:]:
        day = datetime.strptime(stamp, "%d/%m/%Y").date()
        if (previous and previous > day or day > today or kind not in {"A", "B", "C", "B,C"}
                or spacer or not title.strip() or not detail.strip()):
            raise ValueError("Incomplete series break record")
        previous = day
        if day.strftime("%Y-%m") == month:
            selected.append(dict(date=day.isoformat(), break_type=kind, series=title, details=detail))
    return selected, dict(latest_data=previous.isoformat(), total=len(rows) - 7, returned=len(selected))


def fetch(url):
    return nzfetch.fetch_text(url, timeout=12, max_bytes=1_000_000, allowed_hosts={"www.rba.gov.au"}, same_page=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", metavar="YYYY-MM")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Supply the calendar month as YYYY-MM")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, notes = balances(fetch(url), args.month, today)
        meta = {**provenance(url, PUBLISHER, licence=TERMS), **notes}
        url = BREAKS
        notices, counts = breaks(fetch(url), rows[0]["month"], today)
        meta["breaks"] = {**provenance(url, PUBLISHER, licence=TERMS), **counts, "notices": notices}
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, OverflowError, csv.Error) as exc:
        code, message = 6, f"Invalid RBA table: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=TERMS))


def main(argv):
    payload = lookup(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print("RBA C1.2 | 2 of 2 categories | latest month {latest_data} | table dated {table_date}".format(**meta))
        print(meta["scope"])
        for row in payload["results"]:
            print(row["month"], row["category"])
            for label, key in FIELDS.values():
                unit = "thousand" if key.endswith("_thousands") else "AUD million"
                print(" ", label, row[key], unit, row["series_ids"][key])
        print("{attribution} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("Series breaks {returned} of {total} | {source_url} | retrieved {retrieved_at}".format(**meta["breaks"]))
        for note in meta["breaks"]["notices"]:
            print("{date} | {break_type} | {series} | {details}".format(**note))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
