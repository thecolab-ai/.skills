#!/usr/bin/env python3
"""Canonical Python CLI for nz-customs-exchange-rates."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.customs.govt.nz/business/import/customs-rates-of-exchange"
PUBLISHER = "New Zealand Customs Service"
LICENCE = "CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def fragment(page, start, end):
    # The two server-rendered fragments are well-formed XML, unlike the full page.
    if page.count(start) != 1:
        raise ValueError(f"Missing or ambiguous Customs element {start}")
    body, sep, _ = page.split(start)[1].partition(end)
    if not sep:
        raise ValueError("Incomplete Customs page")
    return ET.fromstring(start + body + end)


def parse_rates(page, today):
    table = fragment(page, '<table class="exchange-table">', '</table>')
    selector = fragment(page, '<select id="exchange-rates-country-select"', '</select>')
    countries = [opt.text for opt in selector.findall("option") if opt.get("value")]
    if [node.tag for node in table] != ["thead", "tbody"] or len(table[0]) != 1:
        raise ValueError("Customs table structure changed")
    headers = [" ".join(" ".join(cell.itertext()).split()) for cell in table[0][0]]
    if headers[:3] != ["Country or territory", "Code", "Currency"] or len(headers) != 5:
        raise ValueError("Unexpected Customs columns")
    periods = []
    for header in headers[3:]:
        match = re.fullmatch(r"Rate from: (\d\d/\d\d/\d{4}) to (\d\d/\d\d/\d{4})", header)
        if not match:
            raise ValueError("Missing Customs date range")
        start, end = [datetime.strptime(s, "%d/%m/%Y").date() for s in match.groups()]
        if (end - start).days != 13 or (periods and (start - periods[-1][1]).days != 1):
            raise ValueError("Expected consecutive inclusive fortnights")
        periods.append((start, end))
    if not periods[0][0] <= today <= periods[-1][1]:
        raise ValueError(f"Stale or future Customs table, no coverage for {today} NZ")

    rows = []
    codes = set()
    for tr in table[1]:
        if tr.tag != "tr" or len(tr) != 5 or any(c.tag != "td" or len(c) for c in tr):
            raise ValueError("Unexpected Customs row layout")
        country, code, name, *rates = [(cell.text or "").strip() for cell in tr]
        if not country or not name or not re.fullmatch("[A-Z]{3}", code) or code in codes:
            raise ValueError("Missing or duplicate Customs currency")
        codes.add(code)
        for (start, end), rate in zip(periods, rates):
            if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,10})?", rate) or float(rate) <= 0:
                raise ValueError(f"Invalid rate for {code}")
            rows.append(dict(country=country, code=code, currency=name,
                             foreign_units_per_nzd=rate, valid_from=start.isoformat(),
                             valid_to=end.isoformat(), current=start <= today <= end))
    if not rows or len(codes) != len(countries) or {r["country"] for r in rows} != set(countries):
        raise ValueError("Incomplete table or mismatch with Customs country list")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="New Zealand Customs exchange rates")
    sub = parser.add_subparsers(dest="command", required=True)
    rates = sub.add_parser("rates", help="show both published fortnights", allow_abbrev=False)
    rates.add_argument("--code", type=str.upper, help="published currency code such as USD")
    rates.add_argument("--on", help="NZ clearance date YYYY-MM-DD or today")
    rates.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.on not in (None, "today"):
            try:
                if date.fromisoformat(args.on).isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --on YYYY-MM-DD or today") from None
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, max_bytes=2_000_000,
                                 allowed_hosts={"www.customs.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).astimezone(NZ).date()
        rows = parse_rates(page, today)
        meta.update(latest_data=rows[-1]["valid_to"], timezone="Pacific/Auckland",
                    published=len(rows), complete=True)
        if args.code is not None:
            rows = [r for r in rows if r["code"] == args.code]
            if not rows:
                raise InputError("Currency code not in the Customs table")
        if args.on:
            day = today.isoformat() if args.on == "today" else args.on
            selected = [r for r in rows if r["valid_from"] <= day <= r["valid_to"]]
            if not selected:
                raise InputError(f"Outside published dates {rows[0]['valid_from']} to {rows[-1]['valid_to']}")
            rows = selected
        meta["returned"] = len(rows)
        payload = result_envelope(rows, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta,
                                 retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError) as exc:
        payload = error_envelope(6, str(exc), meta)

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        for r in rows:
            mark = " (current)" if r["current"] else ""
            print(f"{r['valid_from']} to {r['valid_to']} NZ{mark}  {r['country']}  "
                  f"{r['foreign_units_per_nzd']} {r['code']} ({r['currency']}) per NZD")
        print(f"{len(rows)} of {meta['published']} rates (complete table fetched)")
        print(f"{PUBLISHER} ({LICENCE}) {SOURCE_URL} retrieved {meta['retrieved_at']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
