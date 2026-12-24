#!/usr/bin/env python3
"""Look up weighted average paid deposit rates in RBA F4.1."""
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

URL = "https://www.rba.gov.au/statistics/tables/csv/f4.1-data.csv"
PUBLISHER = "Reserve Bank of Australia"
TERMS = "RBA Copyright and Disclaimer Notice and APRA rights https://www.rba.gov.au/copyright/"
GROUPS = {"total": "T", "households": "H", "institutions": "I"}
BASES = {"PDRO": "Outstanding", "PDROA": "Outstanding; At-call",
         "PDROT": "Outstanding; Term Deposits", "PDRNT": "New; Term Deposits"}
SCOPE = ("Indicative weighted averages for reporting ADIs with at least AUD 4 billion in deposits. "
         "Includes non-interest-bearing transaction accounts. Excludes offsets. Subject to revision.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def rba_date(value):
    return datetime.strptime(value, "%d-%b-%Y").date()


def parse_table(text, sector, requested, today):
    rows = [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r]
    if not rows or rows[0] != ["F4.1 PAID DEPOSIT RATES"] or len(rows) < 11:
        raise ValueError("Incomplete RBA F4.1")
    if any(len(r) != 13 for r in rows[1:]):
        raise ValueError("Unexpected width of paid deposit table")
    headers = {r[0]: r[1:] for r in rows[1:9]}
    ids = []
    titles = []
    for prefix, basis in BASES.items():
        for group, suffix in GROUPS.items():
            ids.append(prefix + suffix)
            titles.append(f"Deposit rates; {basis}; {group.title()}")
    expected = {"Series ID": ids, "Title": titles, "Units": ["Per cent per annum"] * 12,
                "Source": ["APRA; RBA"] * 12, "Frequency": ["Monthly"] * 12, "Type": ["Original"] * 12}
    for key, values in expected.items():
        if headers.get(key) != values:
            raise ValueError(f"Unexpected {key}")
    if not all(d.startswith("Weighted average interest rate paid") for d in headers["Description"]):
        raise ValueError("Changed measure")
    publication, = set(map(rba_date, headers["Publication date"]))
    if publication > today:
        raise ValueError(f"Future publication date {publication}")
    previous = None
    periods = {}
    for stamp, *rates in rows[9:]:
        day = rba_date(stamp)
        if ((day + timedelta(days=1)).day != 1
                or previous and day.replace(day=1) != previous + timedelta(days=1)):
            raise ValueError("Missing or repeated month end")
        if not all(re.fullmatch(r"-?\d{1,2}\.\d", value) for value in rates):
            raise ValueError("Missing or invalid rate")
        periods[day.strftime("%Y-%m")] = rates
        previous = day
    if not 0 < (publication - previous).days <= 60:
        raise ValueError("Last month inconsistent with publication date")
    stamp_key = previous.strftime("%Y-%m")
    target = requested or stamp_key
    if target not in periods:
        raise InputError(f"Month unavailable. File covers {next(iter(periods))} through {stamp_key}")
    selected = []
    for code, title, rate in zip(ids, titles, periods[target], strict=True):
        if code.endswith(GROUPS[sector]):
            selected.append(dict(series_id=code, title=title, month=target, rate_percent_pa=rate))
    return selected, dict(latest_data=stamp_key, publication_date=publication.isoformat(),
                          attribution=f"Source: RBA {publication.year} and APRA", scope=SCOPE + (" Warning: this RBA release may be out of date." if (today - publication).days > 45 else ""),
                          returned=len(selected), total=len(ids), complete_file=True,
                          first_month=next(iter(periods)), months=len(periods))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sector", choices=GROUPS)
    parser.add_argument("--month", metavar="YYYY-MM")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Supply the calendar month as YYYY-MM")
        text = nzfetch.fetch_text(url, timeout=10, max_bytes=500_000, allowed_hosts={"www.rba.gov.au"}, same_page=True)
        rows, notes = parse_table(text, args.sector, args.month, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, PUBLISHER, licence=TERMS), **notes})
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
        print("F4.1 | {returned} of {total} series | latest month {latest_data} | published {publication_date}".format(**meta))
        for row in payload["results"]:
            print("{month} | {series_id} | {title} | {rate_percent_pa}% p.a.".format(**row))
        print(meta["scope"])
        print("{attribution} | {source_url} | retrieved {retrieved_at}".format(**meta))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
