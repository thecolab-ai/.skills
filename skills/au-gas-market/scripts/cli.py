#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-market."""
from __future__ import annotations

import argparse
import csv
import io
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/STTM/int651_v1_ex_ante_market_price_rpt_1.csv"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HUBS = {"ADL": "Adelaide", "BRI": "Brisbane", "SYD": "Sydney"}
AEST = timezone(timedelta(hours=10))
COLUMNS = {"gas_date", "hub_identifier", "hub_name", "ex_ante_market_price",
           "administered_price_period", "cap_applied", "administered_price_cap", "report_datetime"}


def parse_price(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("Non-finite STTM price")
    return value


def parse(text, now):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    names = reader.fieldnames or []
    if not COLUMNS.issubset(names) or len(names) != len(set(names)):
        raise ValueError("Missing or repeated INT651 columns")
    records = {}
    report = None
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Wrong number of CSV fields")
        issued = datetime.strptime(row["report_datetime"], "%d %b %Y %H:%M:%S").replace(tzinfo=AEST)
        if report and issued != report:
            raise ValueError("Mixed INT651 report timestamps")
        report = issued
        day = datetime.strptime(row["gas_date"], "%d %b %Y").date()
        code = row["hub_identifier"]
        if code not in HUBS or row["hub_name"] != HUBS[code] or (day, code) in records:
            raise ValueError("Unknown or duplicate hub for gas day")
        admin, capped = row["administered_price_period"], row["cap_applied"]
        cap = row["administered_price_cap"]
        if admin not in ("Y", "N") or capped not in ("", "Y", "N") or (capped == "Y") != bool(cap):
            raise ValueError("Missing or inconsistent price flags")
        records[day, code] = dict(gas_day=day.isoformat(), hub=code, hub_name=HUBS[code],
                                  ex_ante_aud_per_gj=parse_price(row["ex_ante_market_price"]),
                                  administered_price_period=admin, cap_applied=capped or None,
                                  administered_price_cap_aud_per_gj=parse_price(cap) if cap else None)
    if not report or not timedelta(0) <= now - report <= timedelta(hours=26):
        raise ValueError("Empty, stale or future INT651 report")
    expected = [(report.date() + timedelta(days=n), hub) for n in range(1, -6, -1) for hub in HUBS]
    if set(expected) != set(records):
        raise ValueError("Expected three hubs for every gas day from report date minus five to plus one")
    return report, [records[key] for key in expected]


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO STTM ex ante gas prices", allow_abbrev=False)
    parser.add_argument("--hub", type=str.upper, choices=HUBS, help="default all three hubs")
    parser.add_argument("--day", help="gas day YYYY-MM-DD (default all published days)")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-market: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.day is not None:
            try:
                if datetime.strptime(args.day, "%Y-%m-%d").date().isoformat() != args.day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD")
        text = nzfetch.fetch_text(SOURCE_URL, timeout=10, max_bytes=100_000,
                                  allowed_hosts={"nemweb.com.au"}, encoding="utf-8-sig")
        report, records = parse(text, now())
        selected = [r for r in records if (not args.hub or args.hub == r["hub"])
                    and (not args.day or args.day == r["gas_day"])]
        if not selected:
            raise InputError(f"Choose a gas day from {records[-1]['gas_day']} to {records[0]['gas_day']}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=records[0]["gas_day"])
    meta.update(reported_at=report.isoformat(), total=len(records), returned=len(selected), complete=True)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AEMO STTM ex ante prices, issued {report.isoformat()} ({len(selected)}/21, file complete)")
        print("Gas day (06:00 AEST) | Hub | AUD/GJ | Administered | Capped | Cap AUD/GJ")
        for r in selected:
            cap = r["administered_price_cap_aud_per_gj"]
            print(f"{r['gas_day']} | {r['hub_name']} | {r['ex_ante_aud_per_gj']:.4f} | "
                  f"{r['administered_price_period']} | {r['cap_applied'] or '-'} | "
                  f"{cap if cap is not None else '-'}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
