#!/usr/bin/env python3
"""Canonical Python CLI for au-lng-shipments."""
from __future__ import annotations

import argparse
import csv
import io
import re
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBLNGShipments.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
FACILITIES = {
    "544272": "QCLNG LNG Plant", "544273": "Australia Pacific LNG", "544276": "GLNG (Curtis Island)",
}
COLUMNS = ["TransactionId", "FacilityId", "FacilityName", "VolumePJ", "ShipmentDate", "VersionDateTime"]
NOTE = ("Delayed monthly reports. Coverage may be partial. Zero PJ is as filed. "
        "Record counts do not establish cargo counts.")


def parse(text, current):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    if reader.fieldnames != COLUMNS:
        raise ValueError("Missing or changed LNG shipment columns")
    seen = set()
    rows = []
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Wrong number of CSV fields")
        site, key = row["FacilityId"], row["TransactionId"]
        if FACILITIES.get(site) != row["FacilityName"]:
            raise ValueError("Unexpected LNG facility")
        if not re.fullmatch(r"LNG_SHIP_[0-9]+", key) or key in seen:
            raise ValueError("Invalid or repeated shipment ID")
        seen.add(key)
        volume = row["VolumePJ"]
        if not re.fullmatch(r"[0-9]{1,7}[.][0-9]{3}", volume):
            raise ValueError("Missing or invalid PJ")
        day = datetime.strptime(row["ShipmentDate"], "%d %b %Y 00:00:00").date()
        version = datetime.strptime(row["VersionDateTime"], "%d %b %Y %H:%M:%S").date()
        if max(day, version) > current.date():
            raise ValueError("Future shipment or submission date")
        rows.append(dict(shipment_date=day.isoformat(), facility=row["FacilityName"], facility_id=site,
                         transaction_id=key, volume_pj=volume, submission_date=version.isoformat()))
    rows.sort(key=lambda r: (r["shipment_date"], r["transaction_id"]))
    if not rows or rows[-1]["shipment_date"] < (current.date() - timedelta(days=93)).isoformat():
        raise ValueError("Empty or stale monthly shipment file")
    return rows


def facility_id(name):
    for site, label in FACILITIES.items():
        if name == site or name.casefold() == label.casefold():
            return site
    raise InputError("Expected name or ID: " + ", ".join(f"{n} ({k})" for k, n in FACILITIES.items()))


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO Gas Bulletin Board LNG shipments", allow_abbrev=False)
    parser.add_argument("--facility", type=facility_id, help="published name or ID")
    parser.add_argument("--month", help="shipment month YYYY-MM (default latest reported)")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-lng-shipments: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Expected --month YYYY-MM")
        text = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=2_000_000,
                                  allowed_hosts={"nemweb.com.au"}, encoding="utf-8-sig")
        rows = parse(text, now())
        first, last = rows[0]["shipment_date"], rows[-1]["shipment_date"]
        month = args.month or last[:7]
        period = [r for r in rows if r["shipment_date"].startswith(month)]
        if not first[:7] <= month <= last[:7]:
            raise InputError(f"Select a reported month from {first[:7]} to {last[:7]}")
        selected = [r for r in period if not args.facility or r["facility_id"] == args.facility]
        if not selected:
            raise ValueError("No matching reports for this month, volume unknown")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=last)
    reported = str(sum(Decimal(r["volume_pj"]) for r in selected))
    missing = [v for k, v in FACILITIES.items() if not any(r["facility_id"] == k for r in period)]
    meta.update(month=month, first_date=first, file_rows=len(rows), total=len(period),
                returned=len(selected), reported_sum_pj=reported, paging_complete=True,
                missing_plants_in_month=missing, coverage="unknown", note=NOTE)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        print(f"AEMO LNG {month}, showing {len(selected)}/{len(period)} records, selected sum {reported} PJ")
        print(NOTE)
        if missing:
            print("No reports this month for " + ", ".join(missing))
        print("Shipment date | ID | Plant | Transaction | PJ | Submission date")
        for r in selected:
            print(f"{r['shipment_date']} | {r['facility_id']} | {r['facility']} | {r['transaction_id']} | "
                  f"{r['volume_pj']} | {r['submission_date']}")
        print(f"File spans {first} to {last}. Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
