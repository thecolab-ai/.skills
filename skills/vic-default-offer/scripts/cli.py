#!/usr/bin/env python3
"""Canonical Python CLI for vic-default-offer."""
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

SOURCE_URL = "https://www.esc.vic.gov.au/electricity-and-gas/prices-tariffs-and-benchmarks/victorian-default-offer"
PUBLISHER = "Essential Services Commission Victoria"
LICENCE = "© Essential Services Commission. All rights reserved."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ZONES = {"ausnet": "AusNet Services", "citipower": "CitiPower", "jemena": "Jemena",
         "powercor": "Powercor", "united": "United Energy"}
CONTROLLED = "Usage charge: controlled load ($ per kWh) 1"
TABLES = {
    ("domestic", "flat"): ["Usage charge structure", "Usage charge (not controlled load) ($ per kWh)", CONTROLLED],
    ("small-business", "flat"): ["Usage charge structure", "Usage charge ($ per kWh)"],
    ("domestic", "time-of-use"): [
        "Peak usage charge 4 pm to 9 pm everyday ($ per kWh)",
        "Off peak usage charge 9 pm to 11 am everyday ($ per kWh)",
        "Solar soak usage charge 11 am to 4 pm everyday ($ per kWh)", CONTROLLED],
    ("small-business", "time-of-use"): [
        "Peak usage charge 9 am to 9 pm weekdays ($ per kWh)",
        "Off peak usage charge all other times ($ per kWh)"],
}
NOTICE = ("Includes GST. Times are Victorian local time. Controlled load requires an available controlled "
          "load or dedicated circuit. Small business tables apply below 40 MWh per year.")


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def amount(value):
    if not re.fullmatch(r"\$[0-9]+\.[0-9]{4}", value):
        raise ValueError("Expected a dollar rate with four decimal places")
    return value[1:]


def flat_rates(structure, values):
    blocks = re.findall(r"Block [12] \([^()]*\)", structure)
    if structure == "Anytime":
        blocks = [structure]
    elif len(blocks) != 2 or " ".join(blocks) != structure or not blocks[1].startswith("Block 2 "):
        raise ValueError("Unknown flat usage blocks")
    return [{"period": label, "aud_per_kwh": amount(value)}
            for label, value in zip(blocks, values.split(), strict=True)]


def parse_table(table, customer, tariff):
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        rows.append([clean(cell) for cell in cells])
    headings = TABLES[customer, tariff]
    expected = ["Distribution zone", "Supply charge ($ per day)", *headings]
    if not rows or [s.lower() for s in rows[0]] != [s.lower() for s in expected]:
        raise ValueError(f"Changed {customer} {tariff} charges or time bands")
    result = []
    seen = set()
    for row in rows[1:]:
        if len(row) != len(expected) or row[0] in seen or row[0] not in ZONES.values():
            raise ValueError("Invalid zone row or duplicate zone")
        zone, daily, *charges = row
        seen.add(zone)
        record = dict(zone=zone, customer=customer, tariff=tariff, daily_supply_aud=amount(daily))
        if customer == "domestic":
            record["controlled_load_aud_per_kwh"] = amount(charges.pop())
        if tariff == "flat":
            record["usage"] = flat_rates(*charges)
        else:
            record["usage"] = [
                {"period": heading.removesuffix(" ($ per kWh)"), "aud_per_kwh": amount(value)}
                for heading, value in zip(headings, charges)]
        result.append(record)
    if seen != set(ZONES.values()):
        raise ValueError("Incomplete distribution zones")
    return result


def parse(page, now):
    dates = re.findall(r"current tariffs that electricity retailers can charge customers on the Victorian "
                       r"Default Offer apply from 1 July (\d{4}) to 30 June (\d{4})\.", clean(page))
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous Victorian Default Offer dates")
    start, end = map(int, dates[0])
    # At both July boundaries Melbourne uses AEST.
    first, last = date(start, 7, 1), date(end, 6, 30)
    if end != start + 1 or not first <= now.astimezone(timezone(timedelta(hours=10))).date() <= last:
        raise ValueError(f"Stale or future Victorian Default Offer period {first} to {last}")
    parts = re.split(r"<table\b[^>]*>(.*?)</table>", page, flags=re.S)
    if len(parts) != 9:
        raise ValueError("Expected four Victorian Default Offer tables")
    result = []
    for i, (customer, tariff) in enumerate(TABLES):
        caption = clean(parts[2*i])
        if customer == "domestic":
            label = "domestic customers (including GST)"
            if "Only if a controlled load or dedicated circuit is available" not in clean(parts[2*i+2]):
                raise ValueError("Missing controlled load condition")
        else:
            label = "small business customers with consumption less than 40 MWh per year (including GST)"
        if label not in caption:
            raise ValueError("Changed customer group or GST basis")
        result.extend(parse_table(parts[2*i+1], customer, tariff))
    return first.isoformat(), last.isoformat(), result


def now():
    return datetime.now(timezone.utc)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Victorian Default Offer tariffs", allow_abbrev=False)
    parser.add_argument("--zone", choices=ZONES, type=str.lower)
    parser.add_argument("--customer", choices=("domestic", "small-business"))
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"vic-default-offer: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=10, allowed_hosts={"www.esc.vic.gov.au"}, max_bytes=1_000_000)
        start, end, rows = parse(page, now())
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Invalid Victorian tariff page: {exc}")

    selected = [r for r in rows if (not args.zone or r["zone"] == ZONES[args.zone])
                and (not args.customer or r["customer"] == args.customer)]
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=start)
    meta.update(effective_from=start, effective_through=end, total=len(rows), returned=len(selected),
                complete=True, notice=NOTICE, time_zone="Australia/Melbourne")
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"© Essential Services Commission | VDO {start} through {end} | {len(selected)}/20 complete")
        print(NOTICE)
        for r in selected:
            print(f"{r['zone']} {r['customer']} {r['tariff']} | supply {r['daily_supply_aud']} AUD/day")
            for rate in r["usage"]:
                print(f"  {rate['period']} | {rate['aud_per_kwh']} AUD/kWh")
            if "controlled_load_aud_per_kwh" in r:
                print(f"  Controlled load | {r['controlled_load_aud_per_kwh']} AUD/kWh")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
