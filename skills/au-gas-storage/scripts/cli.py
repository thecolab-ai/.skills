#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-storage."""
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

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
FACILITIES = {
    "530038": ("Dandenong LNG", "VIC"), "530042": ("Iona UGS", "VIC"),
    "550046": ("Moomba Storage", "SA"), "520060": ("NGS", "NSW"),
    "540040": ("RUGS", "QLD"), "540062": ("SSSF", "QLD"),
}
COLUMNS = {"GasDate", "FacilityName", "FacilityId", "FacilityType", "HeldInStorage",
           "CushionGasStorage", "State", "LastUpdated"}


def quantity(text):
    if not text:
        return None
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError("Invalid storage quantity")
    return value


def parse(text, current):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    names = reader.fieldnames or []
    if not COLUMNS.issubset(names) or len(names) != len(set(names)):
        raise ValueError("Missing or repeated gas storage columns")
    days = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Wrong number of CSV fields")
        site = row["FacilityId"]
        if row["FacilityType"] != "STOR" and site not in FACILITIES:
            continue
        if row["FacilityType"] != "STOR" or FACILITIES.get(site) != (row["FacilityName"], row["State"]):
            raise ValueError("Unexpected change to the storage facility list")
        day = datetime.strptime(row["GasDate"], "%Y/%m/%d").date()
        update = datetime.strptime(row["LastUpdated"], "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        if update > current or update.date() < day:
            raise ValueError("Invalid storage submission time")
        rows = days.setdefault(day.isoformat(), {})
        if site in rows:
            raise ValueError("Repeated storage facility on a gas day")
        rows[site] = dict(gas_day=day.isoformat(), facility=row["FacilityName"], facility_id=site,
                          state=row["State"], held_tj=quantity(row["HeldInStorage"]),
                          cushion_tj=quantity(row["CushionGasStorage"]), updated_at=update.isoformat())
    yesterday = current.date() - timedelta(days=1)
    earliest = yesterday if current.hour >= 14 else yesterday - timedelta(days=1)
    if not days or not earliest.isoformat() <= max(days) <= yesterday.isoformat():
        raise ValueError("Empty, stale or future gas storage report")
    return days


def facility_id(name):
    for site, (label, _) in FACILITIES.items():
        if name == site or name.casefold() == label.casefold():
            return site
    raise InputError("Expected facility name or ID: " + ", ".join(f"{n} ({k})" for k, (n, _) in FACILITIES.items()))


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO Gas Bulletin Board storage stocks", allow_abbrev=False)
    parser.add_argument("--facility", type=facility_id, help="published name or ID")
    parser.add_argument("--day", help="recent gas day YYYY-MM-DD (default latest reported)")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-storage: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.day is not None:
            try:
                if datetime.strptime(args.day, "%Y-%m-%d").date().isoformat() != args.day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD")
        text = nzfetch.fetch_text(SOURCE_URL, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"nemweb.com.au"}, encoding="utf-8-sig")
        days = parse(text, now())
        day = args.day or max(days)
        if day not in days:
            if min(days) <= day <= max(days):
                raise ValueError("Missing storage reports for the requested day")
            raise InputError(f"Choose a gas day from {min(days)} to {max(days)}")
        rows = days[day]
        missing = [name for site, (name, _) in FACILITIES.items() if site not in rows or
                   rows[site]["held_tj"] is None or rows[site]["cushion_tj"] is None]
        selected = [r for key, r in rows.items() if not args.facility or key == args.facility]
        if not selected or all(r["held_tj"] is None for r in selected):
            raise ValueError(f"Storage level unknown for selection on {day}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=max(days))
    meta.update(total=len(rows), returned=len(selected), expected=len(FACILITIES),
                complete=not missing, missing_or_incomplete=missing, first_day=min(days))
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AEMO storage for gas day {day}, showing {len(selected)}/{len(rows)} reported facilities")
        if missing:
            print("Partial, missing reports or values: " + ", ".join(missing))
        print("Facility | ID | State | Held TJ | Cushion TJ | Updated AEST")
        for r in selected:
            held, cushion = (r[key] if r[key] is not None else "unknown" for key in ("held_tj", "cushion_tj"))
            print(f"{r['facility']} | {r['facility_id']} | {r['state']} | {held} | {cushion} | {r['updated_at']}")
        print(f"Available {min(days)} to {max(days)}. Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
