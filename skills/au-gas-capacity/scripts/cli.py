#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-capacity."""
from __future__ import annotations

import argparse
import csv
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBShortTermCapacityOutlookFuture.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
HEADER = ("FacilityId,FacilityName,CapacityType,CapacityTypeDescription,FlowDirection,GasDate,"
          "OutlookQuantity,Description,CapacityDescription,ReceiptLocation,ReceiptLocationName,"
          "DeliveryLocation,DeliveryLocationName,LastUpdated").split(",")
TYPES = {"MDQ": "Daily maximum firm capacity under the expected operating conditions",
         "STORAGE": "Holding capacity in storage"}
WARNING = ("Outlook only. MDQ is daily maximum firm capacity under expected conditions. STORAGE is "
           "holding capacity. Keep routes separate. Older values may carry forward. Actual availability "
           "and coverage of unlisted facilities unknown.")


def location(code, name):
    if code == "-1" and not name:
        return None
    if not code.isdigit() or not name.strip():
        raise ValueError("Invalid route location")
    return {"id": code, "name": name}


def parse(text, current):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER or "\ufffd" in text or not text.endswith("\n"):
        raise ValueError("Unexpected or truncated capacity CSV")
    records, facilities = {}, {}
    for fid, name, kind, definition, direction, raw, qty, note, conditions, src, start, dst, end, last in reader:
        day = datetime.strptime(raw, "%Y/%m/%d").date()
        updated = datetime.strptime(last, "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        if (not fid.isdigit() or not name.strip() or facilities.setdefault(fid, name) != name
                or TYPES.get(kind) != definition or direction not in ("NONE", "RECEIPT", "DELIVERY", "PROCESSED")
                or not re.fullmatch(r"[0-9]+\.[0-9]{3}", qty) or updated > current):
            raise ValueError("Unexpected facility, capacity, direction or update time")
        receipt, delivery = location(src, start), location(dst, end)
        key = fid, kind, direction, src, dst
        bucket = records.setdefault(day, {})
        if key in bucket or bool(receipt) != bool(delivery):
            raise ValueError("Duplicate or incomplete capacity route")
        bucket[key] = dict(facility_id=fid, name=name, gas_day=day.isoformat(), capacity_type=kind,
                           direction=direction, receipt=receipt, delivery=delivery, capacity_tj=qty,
                           description=note.strip() or None, conditions=conditions.strip() or None,
                           last_updated=updated.isoformat(), older_than_48h=current - updated > timedelta(hours=48))
    if not records or not (current - timedelta(hours=6)).date() <= min(records) <= current.date():
        raise ValueError("Empty, stale or future gas day window")
    days = [min(records) + timedelta(days=i) for i in range(7)]
    keys = records[days[0]].keys()
    if any(records.get(day, {}).keys() != keys for day in days):
        raise ValueError("Missing or inconsistent routes within seven-day outlook")
    rows = [records[day][key] for key in sorted(keys) for day in days]
    if max(r["last_updated"] for r in rows) < (current - timedelta(days=2)).isoformat():
        raise ValueError("No recent updates in report")
    return rows, days, sum(map(len, records.values()))


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gas Bulletin Board capacity outlook", allow_abbrev=False)
    parser.add_argument("--facility", help="exact facility name or numeric ID")
    parser.add_argument("--day", type=int, choices=range(7), help="offset from first gas day, 0 to 6")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-capacity: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = args.facility.strip().casefold() if args.facility is not None else None
        if term == "":
            raise InputError("Supply a facility name or ID")
        text = nzfetch.fetch_text(SOURCE_URL, timeout=12, max_bytes=2_000_000,
                                  allowed_hosts={"nemweb.com.au"}, encoding="utf-8-sig")
        records, days, count = parse(text, now())
        selected = [r for r in records if term is None or term in (r["facility_id"], r["name"].casefold())]
        if not selected:
            raise InputError("Facility absent. Use the exact name or ID from the full report.")
        if args.day is not None:
            selected = [r for r in selected if r["gas_day"] == days[args.day].isoformat()]
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=days[-1].isoformat())
    meta.update(first_gas_day=days[0].isoformat(), total=len(records), returned=len(selected),
                file_rows=count, facilities=len({r["facility_id"] for r in records}), paging_complete=True,
                warning=WARNING)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"AEMO gas capacity {days[0]} to {days[-1]} | {len(selected)} of {len(records)} outlook rows "
              f"across {meta['facilities']} facilities | full CSV read ({count} rows including later dates)")
        print(WARNING)
        for r in selected:
            age = " (over 48h old)" if r["older_than_48h"] else ""
            start, end = r["receipt"], r["delivery"]
            route = f"{start['name']} ({start['id']}) to {end['name']} ({end['id']})" if start else "route unspecified"
            print(f"{r['gas_day']} | {r['name']} ({r['facility_id']}) | {r['capacity_type']} "
                  f"{r['direction']} | {route} | {r['capacity_tj']} TJ | {r['last_updated']}{age} | "
                  f"{r['description'] or '-'} | {r['conditions'] or '-'}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
