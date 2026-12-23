#!/usr/bin/env python3
"""Compare published Australian road death counts with the same period a year earlier."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "National Road Safety Data Hub"
URL = "https://datahub.roadsafety.gov.au/reporting/monthly-road-deaths"
TERMS = "© Commonwealth of Australia. Department copyright terms apply."
STATES = "NSW VIC QLD SA WA TAS NT ACT".split()
HEADINGS = {
    "month": "Monthly deaths by state/territory",
    "ytd": "Annual deaths by state/territory - calendar year to date",
    "rolling": "Annual deaths by state/territory - past 12 months",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("period", choices=HEADINGS, help="month, calendar year to date or preceding 12 months")
    parser.add_argument("--state", choices=STATES + ["AU"], type=str.upper, help="default all and Australia")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def single(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous report date or table")
    return matches[0]


def report_dates(text, today):
    label = single(r">\s*Road deaths in ([A-Za-z]+ [0-9]{4})\s*</span>", text)
    end = datetime.strptime(label, "%B %Y").date()
    released = datetime.strptime(single(r"Release date:\s*(\d{1,2} [A-Za-z]+ \d{4})\s*<", text), "%d %b %Y").date()
    if released.year * 12 + released.month <= end.year * 12 + end.month or released > today:
        raise ValueError("inconsistent observation month and release date")
    if today - released > timedelta(days=62) or today - end > timedelta(days=100):
        raise ValueError("stale monthly report")
    return end, released


def count(value):
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
        raise ValueError("missing or invalid death count")
    return int(value.replace(",", ""))


def period_name(period, end, year):
    if period == "month":
        return f"{end:%B} {year}"
    if period == "ytd":
        return f"Jan to {end:%b} {year}"
    return f"12 months ending {end:%B} {year}"


def comparison(text, period, end):
    # Rate tables share the same column labels. Match the count heading first.
    table = single(r"<h5>\s*" + re.escape(HEADINGS[period]) +
                   r"\s*</h5>\s*<table\b[^>]*>(.*?)</table>", text)
    rows = []
    for block in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", block, re.S)
        rows.append([html.unescape(cell).strip() for cell in cells])
    label = {"month": "Current month", "ytd": "Year to date", "rolling": f"12 months ending {end:%B}"}
    if not rows or rows[0] != [label[period], *STATES, "Total"]:
        raise ValueError("unexpected state columns or period")
    if len(rows) < 4 or len(rows[-1]) != 10 or rows[-1][0] != "Latest per cent change":
        raise ValueError("incomplete comparison table")
    pair = []
    for year, row in zip((end.year - 1, end.year), rows[-3:-1]):
        name = period_name(period, end, year)
        expected = str(year) if period == "rolling" else name
        if len(row) != 10 or row[0] != expected:
            raise ValueError("missing or unexpected comparison period")
        values = [count(v) for v in row[1:]]
        if sum(values[:-1]) != values[-1]:
            raise ValueError("state and territory counts disagree with national total")
        pair.append(dict(zip(STATES + ["AU"], values)))
    return pair


def parse(text, args, today):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("incomplete report page")
    end, release = report_dates(text, today)
    before, current = comparison(text, args.period, end)
    rows = [dict(jurisdiction=key, deaths=current[key], previous_deaths=before[key])
            for key in current if not args.state or key == args.state]
    meta = provenance(URL, OWNER, licence=TERMS, latest_data=end.strftime("%Y-%m"))
    meta.update(released=release.isoformat(), period=period_name(args.period, end, end.year),
                previous_period=period_name(args.period, end, end.year - 1), unit="road deaths",
                total=len(rows), paging_complete=True,
                warning="Recent months are preliminary and subject to revision. AU includes all jurisdictions.")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    retry = None
    try:
        args = arguments(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"datahub.roadsafety.gov.au"}, timeout=10, max_bytes=2_000_000)
        # Allow releases on today's calendar date anywhere in mainland Australia.
        report = parse(page, args, datetime.now(timezone(timedelta(hours=11))).date())
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"unusable monthly road deaths report: {exc}"
    else:
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        else:
            meta = report["meta"]
            print(f"{OWNER} · released {meta['released']} · {TERMS}")
            print(f"{URL} · retrieved {meta['retrieved_at']}")
            print(meta["warning"])
            print(f"Road deaths · {meta['period']} / {meta['previous_period']}")
            for row in report["results"]:
                print(f"{row['jurisdiction']:4} {row['deaths']:5,} / {row['previous_deaths']:,}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
