#!/usr/bin/env python3
"""Canonical Python CLI for au-solar-installations."""
from __future__ import annotations

import argparse
import calendar
import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://cer.gov.au/markets/reports-and-data/small-scale-installation-postcode-data"
PUBLISHER = "Clean Energy Regulator"
LICENCE = "Creative Commons Attribution 4.0 International"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


START = {"solar": "2011-01", "battery": "2025-07"}
FETCH = dict(allowed_hosts={"cer.gov.au"}, timeout=10, max_bytes=4_000_000)
NOTE = ("Valid small-scale technology certificates only. Counts include replacements and upgrades, "
        "not unique sites or systems still operating. Recent counts can rise for 12 months.")


def quantity(value):
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
        raise ValueError("Invalid installation quantity")
    return int(value.replace(",", ""))


def summary(html, technology):
    stamp = re.search(r"This data is current as at (\d{1,2} [A-Za-z]+ \d{4})\.", html)
    table = re.search(r"Table 1: Number of small-scale systems installed by year.*?<table\b(.*?)</table>", html, re.S)
    if not stamp or not table:
        raise ValueError("Missing CER summary date or table")
    as_at = datetime.strptime(stamp[1], "%d %B %Y").date()
    if as_at.day != calendar.monthrange(as_at.year, as_at.month)[1]:
        raise ValueError("Expected a month-end summary")
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table[1], re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        rows.append([re.sub("<[^>]+>", "", cell).strip() for cell in cells])
    column = "Solar PV systems (deemed)" if technology == "solar" else "Solar battery systems"
    if (not rows or rows[0].count(column) != 1 or rows[-1][:1] != ["Total"]
            or len(rows[-1]) != len(rows[0])):
        raise ValueError("Changed CER summary totals")
    return as_at, quantity(rows[-1][rows[0].index(column)])


def lookup(text, tech, postcode, month, as_at, national):
    reader = csv.reader(io.StringIO(text), strict=True)
    header = next(reader, [])
    prefix = (["Small Unit Installation Postcode", "Historic Total Installation Quantity (2001 - 2010)"]
              if tech == "solar" else ["Small unit postcode"])
    months = []
    current = date.fromisoformat(START[tech] + "-01")
    while current <= as_at:
        months.append(current)
        current = (current + timedelta(days=32)).replace(day=1)
    expected = [d.strftime("%b %Y - Installation Quantity") for d in months]
    if header != prefix + expected + ["Total Installation Quantity"]:
        raise ValueError("CSV months or columns disagree with the CER summary")
    periods = [d.strftime("%Y-%m") for d in months]
    if month not in periods:
        raise InputError(f"Choose a month between {START[tech]} and {periods[-1]}")
    index = len(prefix) + periods.index(month)
    seen = set()
    summed = 0
    result = None
    for row in reader:
        if len(row) != len(header) or not re.fullmatch("[0-9]{4}", row[0]) or row[0] in seen:
            raise ValueError("Invalid or duplicate CER postcode row")
        seen.add(row[0])
        counts = list(map(quantity, row[1:]))
        if sum(counts[:-1]) != counts[-1]:
            raise ValueError("Postcode total disagrees with installation counts")
        summed += counts[-1]
        if row[0] == postcode:
            result = dict(postcode=postcode, technology=tech, month=month,
                          month_installations=counts[index - 1], total_installations=counts[-1],
                          total_from="2001" if tech == "solar" else START[tech],
                          total_through=periods[-1])
    if not seen or summed != national:
        raise ValueError("Incomplete CSV or national total differs from CER summary")
    if result is None:
        raise InputError("Postcode absent from this CER file. Installation count unknown.")
    return result, len(seen)


def today():
    return datetime.now(timezone.utc).date()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="CER installation counts by postcode", allow_abbrev=False)
    parser.add_argument("technology", choices=START)
    parser.add_argument("postcode", help="four digits including leading zeros")
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-solar-installations: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[0-9]{4}", args.postcode) or args.postcode == "0000":
            raise InputError("Use a four-digit postcode other than 0000")
        if args.month is not None and not re.fullmatch("[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Expected a month in YYYY-MM format")
        tech = args.technology
        as_at, national = summary(nzfetch.fetch_text(url, **FETCH), tech)
        if not 0 <= (today() - as_at).days <= 75:
            return fail(5, f"Stale or future CER summary dated {as_at}")
        url = f"https://cer.gov.au/document/sgu-{tech}-installations-2011-to-present-and-totals"
        data = nzfetch.fetch_text(url, encoding="utf-8-sig", **FETCH)
        month = args.month or as_at.strftime("%Y-%m")
        row, count = lookup(data, tech, args.postcode, month, as_at, national)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}")
    except (ValueError, csv.Error) as exc:
        return fail(6, f"Invalid CER data: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=as_at.isoformat())
    meta.update(summary_url=SOURCE_URL, postcode_rows=count, returned=1, complete=True, coverage=NOTE)
    if args.json:
        print(json.dumps(result_envelope([row], meta), indent=2))
    else:
        print(f"{tech} installations in {args.postcode}: {month} = {row['month_installations']}, "
              f"{row['total_from']} through {row['total_through']} = {row['total_installations']}")
        print(NOTE)
        print(f"{PUBLISHER}, {as_at}, retrieved {meta['retrieved_at']} (1 of {count} rows, file complete)")
        print(url, SOURCE_URL, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
