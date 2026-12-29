#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-reserves."""
from __future__ import annotations

import html, re, unicodedata
import argparse
import csv
import io
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBReservesAndResources.csv"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
HEADER = (
    "FieldId,FieldName,FieldInterestId,DevelopedReserve1P,DevelopedReserve2P,DevelopedReserve3P,"
    "UndevelopedReserve1P,UndevelopedReserve2P,UndevelopedReserve3P,Resources2C,ProductionChangeReserve2P,"
    "ProvedAreaExtensionReserve2P,PercentageChangeReserve2P,UpwardRevisionFrom3PReserveTo2P,"
    "DownwardRevisionFrom2PReserveTo3P,OtherRevisionsReserve2P,MaturitySubClass2P,MaturitySubClass2C,"
    "MinDate2P,MaxDate2P,MinDate2C,MaxDate2C,ExpectedBarriers2C,ResourcesEstimateMethod,"
    "ConversionFactorQtyTCFtoPJ,EconomicAssumption,UpdateReason,PreparedBy,"
    "PreparationIndependenceStatement,EffectiveDate,VersionDateTime"
).split(",")
LABELS = ("1P", "2P", "3P")
WARNING = ("Reported estimates in PJ for each field interest. Same names can have different IDs. "
           "Keep categories and interests separate. Dates can differ. Coverage and current supply unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def timestamp(value):
    if len(value) != 20:
        raise ValueError("Incomplete timestamp")
    return datetime.strptime(value, "%d %b %Y %H:%M:%S").replace(tzinfo=AEST)


def parse(text, current):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER or not text.endswith("\n"):
        raise ValueError("Unexpected or truncated reserves CSV")
    latest, fields, seen = {}, {}, {}
    skipped, invalid = [], set()
    count = 0
    for count, row in enumerate(reader, 1):
        interest = row[2].strip() if len(row) >= 3 else ""
        try:
            if len(row) != len(HEADER) or any("\ufffd" in field for field in row):
                raise ValueError("Incomplete record")
            fid, name = row[0], row[1].strip()
            effective, version = map(timestamp, row[-2:])
            if (not fid.isdigit() or not interest.isdigit() or not name
                    or fields.setdefault(interest, (fid, name)) != (fid, name)
                    or version > current + timedelta(minutes=5)):
                raise ValueError("Invalid field or version")
            key = interest, effective, version
            # Keep the optional context tied to the same effective submission as the PJ values.
            context = tuple(value.strip() or None for value in row[16:24])
            submission = (fid, name, row[3:10], context)
            if key in seen:
                if seen[key] != submission:
                    raise ValueError("Conflicting submissions")
                skipped.append(f"row {count} duplicate interest {interest}")
                continue
            seen[key] = submission
        except ValueError:
            skipped.append(f"row {count} invalid interest {interest if interest.isdigit() else '?'}")
            invalid.add(interest)
            continue
        row[3:10] = [q if re.fullmatch(r"[0-9]+\.[0-9]{3}", q) else None for q in row[3:10]]
        if effective > current:
            continue
        if interest in latest and latest[interest][:2] > (effective, version):
            continue
        unusual = []
        for label, values in (("developed", row[3:6]), ("undeveloped", row[6:9])):
            numbers = [Decimal(q) for q in values if q is not None]
            if numbers != sorted(numbers):
                unusual.append(label)
        record = dict(field_id=fid, name=name, interest_id=interest, effective=effective.isoformat(),
                      version=version.isoformat(), older_than_year=current - effective > timedelta(days=366),
                      developed_pj=dict(zip(LABELS, row[3:6])), undeveloped_pj=dict(zip(LABELS, row[6:9])),
                      maturity_2p=context[0], maturity_2c=context[1],
                      min_date_2p=context[2], max_date_2p=context[3],
                      min_date_2c=context[4], max_date_2c=context[5],
                      expected_barriers_2c=context[6], resources_estimate_method=context[7],
                      partial=None in row[3:10], resources_2c_pj=row[9], nonmonotonic_estimates=unusual)
        latest[interest] = effective, version, record
    for interest in invalid:
        latest.pop(interest, None)
    if not count:
        return [], 0, " No reserve submissions listed. Quantities unknown.", []
    if not latest:
        raise ValueError("No effective reserve submissions")
    future = sorted(fields.keys() - latest.keys() - invalid)
    notice = ""
    if max(v[1] for v in latest.values()) < current - timedelta(days=366):
        notice += " Stale file. No effective submission version in 366 days."
    if future:
        notice += f" Excluded {len(future)} future-only interests: {', '.join(future)}."
    if skipped:
        notice += f" Skipped {len(skipped)} rows: {', '.join(skipped)}. Invalid interests excluded."
    return [latest[k][2] for k in sorted(latest)], count, notice, skipped


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gas Bulletin Board field reserves and resources", allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--field", help="exact field name or field ID")
    group.add_argument("--interest", help="exact field interest ID")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-reserves: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = plain(args.field) if args.field is not None else None
        if term == "" or (args.interest is not None and not args.interest.isdigit()):
            raise InputError("Supply a field name or numeric ID")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=20, max_bytes=5_000_000,
                                             allowed_hosts={"nemweb.com.au"})
        if final != SOURCE_URL:
            raise ValueError("Unexpected report redirect")
        text = body.decode("utf-8-sig", "replace")
        records, count, notice, skipped = parse(text, now())
        selected = [r for r in records if (not term or args.field.strip() == r["field_id"] or term == plain(r["name"]))
                    and (not args.interest or args.interest == r["interest_id"])]
        if not selected and skipped:
            raise ValueError("No verified match." + notice)
        if not selected and records:
            raise InputError("Field or interest not found in usable effective estimates. Reserves unknown." + notice)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    latest = max((r["version"] for r in selected), default=None)
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
    meta.update(total=len(records), returned=len(selected), file_rows=count, unit="PJ",
                paging_complete=True, partial=bool(notice) or any(r["partial"] for r in selected),
                warning=WARNING + notice)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"AEMO field estimates | {len(selected)} of {len(records)} interests | {count} submissions")
        print(meta["warning"])
        for r in selected:
            age = " (over 366 days old)" if r["older_than_year"] else ""
            print(f"{r['name']} ({r['field_id']}) | interest {r['interest_id']} | "
                  f"effective {r['effective']}{age} | version {r['version']}")
            if r["partial"]:
                print("  Partial estimate, missing or invalid quantities are unknown")
            for label in ("developed", "undeveloped"):
                values = r[label + "_pj"]
                print(" ", label, "PJ", " | ".join(f"{key} {values[key] or 'unknown'}" for key in LABELS))
            print("  2C resources", r["resources_2c_pj"] or "unknown", "PJ")
            for category in ("2p", "2c"):
                maturity = r["maturity_" + category]
                first, last = r["min_date_" + category], r["max_date_" + category]
                if maturity or first or last:
                    print(" ", category.upper(), "maturity", maturity or "unknown",
                          "| min date", first or "unknown", "| max date", last or "unknown")
            if r["expected_barriers_2c"]:
                print("  Expected 2C barriers", r["expected_barriers_2c"])
            if r["resources_estimate_method"]:
                print("  Resource estimate method", r["resources_estimate_method"])
            if r["nonmonotonic_estimates"]:
                print("  Check source, values decrease across 1P to 3P:", ", ".join(r["nonmonotonic_estimates"]))
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
