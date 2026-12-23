#!/usr/bin/env python3
"""Canonical Python CLI for nz-asb-unit-prices."""
from __future__ import annotations

import argparse
import json
import sys
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.asb.co.nz/kiwisaver/unit-prices.html"
PUBLISHER = "ASB Bank Limited"
LICENCE = "ASB Bank Limited, no open licence identified"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


SOURCES = {
    "kiwisaver": (SOURCE_URL, "investmentPerformance.asp"),
    "investment": ("https://www.asb.co.nz/investment-advice/unit-prices.html", "latest_unit_prices.asp"),
}
NOTICE = ("Sell price per unit, currency unspecified. Prices usually lag by two business days. "
          "The displayed price may differ from the price at transaction acceptance and processing.")


def cells(table, tag):
    values = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", table, re.S)
    if len(re.findall(rf"<{tag}\b", table)) != len(values):
        raise ValueError("Incomplete price row")
    return [" ".join(unescape(re.sub("<[^>]+>", "", s)).split()) for s in values]


def parse(page, scheme, today):
    if "<!--outerwrapper-->" not in page or re.search(r"""rel=['"]?next""", page, re.I):
        raise ValueError("Unexpected pagination or incomplete response")
    parts = {}
    for key in ("Day", "Month", "Year"):
        options, = re.findall(rf'<select name="current{key}">(.*?)</select>', page, re.S)
        selected, = re.findall(r'<option selected value="(\d+)">', options)
        parts[key] = int(selected)
    default = datetime(parts["Year"], parts["Month"], parts["Day"]).date()
    if (today - default).days not in (0, 1):
        raise ValueError(f"Stale or future default date {default}")
    table, = re.findall(r'<div class="prices">\s*<table\b[^>]*>(.*?)</table>', page, re.S)
    values = cells(table, "td")
    if scheme == "kiwisaver":
        if cells(table, "th") != ["ASB KiwiSaver Scheme fund", "Sell price", "Date"] or len(values) != 21:
            raise ValueError("Changed KiwiSaver prices table")
        entries = zip(values[::3], values[1::3], values[2::3])
    else:
        if (len(values) != 35 or values[:3] != ["", "Sell Price", "ASB Investment Funds"]
                or values[19:21] != ["", "ASB KiwiSaver Scheme"] or cells(table, "th")):
            raise ValueError("Changed Investment Funds table")
        entries = zip(values[3:19:2], values[4:19:2], [None] * 8)
    rows = []
    for name, raw, stamp in entries:
        if not re.fullmatch(r"[A-Za-z ]+ Fund", name) or not re.fullmatch(r"[0-9]+\.[0-9]{4}", raw):
            raise ValueError("Invalid fund or sell price")
        day = datetime.strptime(stamp, "%d %b %Y").date() if stamp is not None else None
        if day and day > default:
            raise ValueError("Price date later than requested date")
        issues = []
        if not day:
            issues.append("freshness unknown")
        elif (today - day).days > 10:
            issues.append("stale")
        if float(raw) == 0:
            issues.append("zero displayed")
        rows.append(dict(fund=name, price_date=day.isoformat() if day else None,
                         raw_sell_price=raw, sell_price=None if "stale" in issues or not float(raw) else raw,
                         warnings=issues))
    if len({r["fund"] for r in rows}) != len(rows) or not any(r["sell_price"] for r in rows):
        raise ValueError("Duplicate funds or no usable prices")
    return default.isoformat(), rows


def lookup(argv):
    parser = ArgumentParser(description="ASB sell prices per unit", allow_abbrev=False)
    parser.add_argument("--scheme", choices=SOURCES, default="kiwisaver")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        url, frame = SOURCES[args.scheme]
        endpoint = "https://www.asb.co.nz/iFrames/" + frame
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        page = nzfetch.fetch_text(endpoint, timeout=15, max_bytes=200_000, allowed_hosts={"www.asb.co.nz"})
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        default, rows = parse(page, args.scheme, datetime.now(NZ).date())
        meta.update(table_url=endpoint, timezone="Pacific/Auckland", scheme=args.scheme,
                    default_form_date=default, total=len(rows), returned=len(rows), paging_complete=True,
                    partial=any(r["warnings"] for r in rows), notice=NOTICE)
        if args.scheme == "kiwisaver":
            meta["latest_data"] = max(r["price_date"] for r in rows if r["sell_price"])
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check ASB price table: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"ASB {meta['scheme']} | {meta['total']} funds | partial={meta['partial']} | dates NZ")
        print(NOTICE)
        for row in data["results"]:
            print(f"{row['fund']} | {row['sell_price'] or 'unknown'} | {row['price_date'] or 'undated'} "
                  f"{', '.join(row['warnings'])}")
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
