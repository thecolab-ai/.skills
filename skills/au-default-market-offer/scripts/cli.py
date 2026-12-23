#!/usr/bin/env python3
"""Canonical Python CLI for au-default-market-offer."""
from __future__ import annotations

import argparse
import html
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.aer.gov.au/industry/retail/default-market-offer"
PUBLISHER = "Australian Energy Regulator (AER)"
LICENCE = "Creative Commons Attribution 4.0 International"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ZONES = {
    "ausgrid": "Ausgrid (NSW)",
    "endeavour": "Endeavour (NSW)",
    "essential": "Essential (NSW)",
    "energex": "Energex (SE QLD)",
    "sapn": "SA Power Networks (SA)",
}
HEADERS = {
    "residential": ["Region", "Flat rate", "Time of Use, Solar Sharer Offer and non-regulated tariffs"],
    "small-business": ["Distribution zone", "Flat rate", "Time of Use and non-regulated tariffs"],
}
NOTICE = "Annual comparison prices at benchmark usage only. Actual bills depend on consumption and rates."


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def number(value):
    if not re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})*", value):
        raise ValueError("Invalid grouped number")
    return int(value.replace(",", ""))


def price(value):
    if not value.startswith("$"):
        raise ValueError("Expected dollar price")
    return number(value[1:])


def table_rows(table, category, common_usage):
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        rows.append([clean(cell) for cell in cells])
    if not rows or rows[0] != HEADERS[category]:
        raise ValueError(f"Changed {category} DMO headings")
    seen = set()
    output = []
    for zone, flat, other in rows[1:]:
        usage = common_usage
        if category == "residential":
            match = re.fullmatch(r"(.+) For annual usage of ([0-9,]+) kWh", zone)
            if not match:
                raise ValueError("Missing residential benchmark consumption")
            zone, usage = match[1], number(match[2])
        if zone not in ZONES.values() or zone in seen:
            raise ValueError("Unexpected or duplicate distribution zone")
        seen.add(zone)
        output.append(dict(zone=zone, customer=category, annual_usage_kwh=usage,
                           flat_rate_aud_per_year=price(flat), other_tariffs=HEADERS[category][2],
                           other_aud_per_year=price(other)))
    if seen != set(ZONES.values()):
        raise ValueError(f"Incomplete {category} DMO zone table")
    return output


def parse(page, now):
    dates = re.findall(r"DMO (\d{4})[-–](\d{2}) is effective in the market from 1 July (\d{4})\. "
                       r"The price caps will not change between 1 July (\d{4}) and 30 June (\d{4})\.", clean(page))
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous DMO effective period")
    year, short, start, repeated, end = dates[0]
    if year != start or start != repeated or int(end) != int(start) + 1 or end[-2:] != short:
        raise ValueError("Inconsistent DMO dates")
    first, last = date(int(start), 7, 1), date(int(end), 6, 30)
    # Both July boundaries fall in standard time. Require coverage across all zones.
    for minutes in (570, 600):
        if not first <= now.astimezone(timezone(timedelta(minutes=minutes))).date() <= last:
            raise ValueError(f"DMO period {first} to {last} outside current dates in one or more zones")
    sections = re.split(r"<table\b[^>]*>(.*?)</table>", page, flags=re.S)
    if (len(sections) < 5 or not clean(sections[0]).endswith("Residential annual comparison prices")
            or clean(page).count("Residential annual comparison prices") != 1):
        raise ValueError("Missing or ambiguous residential comparison section")
    business = re.fullmatch(r"Small business annual comparison prices Comparison prices are based on "
                            r"([0-9,]+) kWh annual usage", clean(sections[2]))
    if not business:
        raise ValueError("Missing small business comparison section or annual usage")
    rows = table_rows(sections[1], "residential", None)
    rows.extend(table_rows(sections[3], "small-business", number(business[1])))
    return first.isoformat(), last.isoformat(), rows


def now():
    return datetime.now(timezone.utc)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AER annual DMO comparison prices", allow_abbrev=False)
    parser.add_argument("--zone", choices=ZONES, type=str.lower)
    parser.add_argument("--customer", choices=HEADERS)
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-default-market-offer: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, allowed_hosts={"www.aer.gov.au"}, max_bytes=1_000_000)
        start, end, rows = parse(page, now())
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Invalid AER page: {exc}")

    selected = [r for r in rows if (not args.zone or r["zone"] == ZONES[args.zone])
                and (not args.customer or r["customer"] == args.customer)]
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=start)
    meta.update(effective_from=start, effective_through=end, total=len(rows), returned=len(selected),
                complete=True, notice=NOTICE)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AER © Commonwealth of Australia | DMO {start} through {end} | {len(selected)}/10 complete")
        print(NOTICE)
        for r in selected:
            print(f"{r['zone']} {r['customer']} at {r['annual_usage_kwh']:,} kWh/year")
            print(f"  Flat rate {r['flat_rate_aud_per_year']:,} AUD/year | "
                  f"{r['other_tariffs']} {r['other_aud_per_year']:,} AUD/year")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
