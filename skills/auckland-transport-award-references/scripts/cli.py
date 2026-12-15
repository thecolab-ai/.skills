#!/usr/bin/env python3
"""Compare AT register entries with MBIE releases and coded GETS observations."""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

SOURCE = "https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data"
PUBLISHER = "Auckland Transport and MBIE"


def reference(value):
    """Keep the complete suffix, including any lot number, and all leading zeros."""
    # Some AT PDFs use U+2010 for the separators in contract numbers.
    value = value.replace("\u2010", "-")
    m = re.fullmatch(r"([0-9]{3}-[0-9]{2}-[0-9]{3,4})(?: *- *| +)"
                     r"([A-Z][A-Z0-9]{1,4}(?:-[0-9]+)?)", value.strip(), re.I | re.ASCII)
    return m[1] + "-" + m[2].upper() if m else None


def stem(ref):
    return "-".join(ref.split("-")[:3])


def rows(path, required, alternatives=()):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or set(required).difference(fields):
            raise ValueError("Missing or duplicate headers. Required fields are " + ", ".join(required))
        for preferred, alias in alternatives:
            if (preferred in fields) == (alias in fields):
                raise ValueError(f"Choose exactly one register column for {preferred}: {preferred} or {alias}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Malformed CSV record ending on line " + str(reader.line_num))
            if any(v.strip() for v in row.values()):
                yield row


def snapshot(path, counts, label):
    fields = ("Posting Agency", "RFx ID", "Reference Number", "Award Type", "Report Date")
    states, dates = defaultdict(set), set()
    for r in rows(path, fields):
        if r["Posting Agency"].strip() != "Auckland Transport":
            continue
        counts[label + "_agency_rows"] += 1
        stamp = r["Report Date"].strip()
        if not re.fullmatch("[0-9]{8}", stamp):
            raise ValueError("Expected an eight-digit report date")
        try:
            dates.add(datetime.strptime(stamp, "%Y%m%d").date())
        except ValueError as exc:
            raise ValueError("Invalid award report date") from exc
        ref, key = reference(r["Reference Number"]), r["RFx ID"].strip()
        if not ref or not re.fullmatch("[0-9]{8}", key):
            counts[label + "_excluded_identifiers"] += 1
            continue
        states[ref, key].add(r["Award Type"].strip())
    if len(dates) != 1:
        raise ValueError("Expected one Auckland Transport report date per snapshot")
    return states, dates.pop()


def check(register, awards, notices=None, previous=None, start=date.min, end=date.max):
    counts = Counter()
    current, asof = snapshot(awards, counts, "current")
    earlier, prior = {}, None
    if previous:
        earlier, prior = snapshot(previous, counts, "previous")
        if prior >= asof:
            raise ValueError("Previous snapshot must predate current snapshot")
    if start > end:
        raise ValueError("Reversed date range")
    outcomes = defaultdict(set)
    if notices:
        for r in rows(notices, ("RFx", "Outcome")):
            key = r["RFx"].strip()
            if not re.fullmatch("[0-9]{8}", key):
                counts["excluded_notice_ids"] += 1
                continue
            outcomes[key].add(r["Outcome"].strip())
            if r.get("Award date if available", "").strip() and r["Outcome"].strip() != "Awarded":
                outcomes[key].add("Review date")
    old_ids = Counter(ref for ref, key in earlier)
    old_refs = Counter(key for ref, key in earlier)
    by_ref, stems, by_rfx = defaultdict(set), defaultdict(set), defaultdict(set)
    for ref, key in current:
        by_ref[ref].add(key)
        stems[stem(ref)].add(ref)
        by_rfx[key].add(ref)
    records = defaultdict(set)
    names = {"Created": "AT created", "Title": "AT title", "Supplier": "AT supplier", "NZD": "AT NZD"}
    for r in rows(register, ("Reference",), names.items()):
        def field(name):
            return r[name if name in r else names[name]].strip()

        try:
            stamp = field("Created")
            created = date.fromisoformat(stamp)
            if created.isoformat() != stamp:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Invalid register creation date, expected YYYY-MM-DD") from exc
        if not start <= created <= end:
            continue
        counts["register_rows"] += 1
        ref = reference(r["Reference"])
        if not ref:
            counts["excluded_register_ids"] += 1
            continue
        records[ref].add((created, field("Title"), field("Supplier"), field("NZD")))
    counts["distinct_references"] = len(records)
    counts["distinct_entries"] = sum(map(len, records.values()))
    counts["collapsed_repeats"] = (counts["register_rows"] - counts["excluded_register_ids"]
                                   - counts["distinct_entries"])
    counts["full_reference_matches"] = counts["stem_only_entries"] = 0
    flags = []
    for ref, variants in sorted(records.items()):
        def flag(reason, **detail):
            counts[reason] += 1
            flags.append(dict(reference=ref, reason=reason, **detail))
        keys = by_ref[ref]
        if len(variants) > 1:
            flag("reused_register_reference", variants=len(variants))
        if not keys:
            candidates = stems[stem(ref)]
            if candidates:
                counts["stem_only_entries"] += len(variants)
                flag("stem_only", candidates=sorted(candidates))
            continue
        counts["full_reference_matches"] += 1
        if len(variants) != 1 or len(keys) != 1:
            if len(keys) > 1:
                flag("multiple_rfx", rfx=sorted(keys))
            continue
        key, = keys
        state = current[ref, key]
        if len(by_rfx[key]) > 1 or len(state) > 1:
            flag("ambiguous_snapshot", rfx=key)
            continue
        before = earlier.get((ref, key))
        if before and (old_ids[ref] > 1 or old_refs[key] > 1 or len(before) > 1):
            counts["ambiguous_previous"] += 1
            before = None
        if before == {"Not Awarded"} and state == {"Awarded"}:
            counts["changed_to_awarded"] += 1
        _, title, supplier, value = next(iter(variants))
        outcome = outcomes.get(key)
        if any(part.upper() in {"", "N/A", "NULL", "-"} for part in (title, supplier, value)):
            flag("incomplete_register", rfx=key)
        elif state == {"Not Awarded"} and outcome == {"No Winner"}:
            flag("check_stage_and_scope", rfx=key)
            if before == state:
                counts["also_not_awarded_previously"] += 1
        elif state == {"Awarded"} and outcome == {"Awarded"}:
            counts["both_marked_awarded"] += 1
        else:
            flag("review_status", rfx=key)
    return dict(report_date=asof.isoformat(), previous_report_date=prior.isoformat() if prior else None,
                notices_supplied=bool(notices), counts=dict(counts), review=flags)


class InputError(ValueError):
    """Invalid command arguments."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--register", required=True, help="AT award register transcription, CSV")
    parser.add_argument("--awards", required=True, help="MBIE award notices export, CSV")
    parser.add_argument("--notices", help="Coded GETS outcomes by RFx ID, CSV")
    parser.add_argument("--previous", help="Earlier MBIE award notices snapshot, CSV")
    parser.add_argument("--start", type=date.fromisoformat, default=date.min, help="First creation date, inclusive")
    parser.add_argument("--end", type=date.fromisoformat, default=date.max, help="Last creation date, inclusive")
    parser.add_argument("--json", action="store_true", help="Include machine-readable provenance")
    meta = provenance(SOURCE, PUBLISHER)
    try:
        args = parser.parse_args()
        if args.start > args.end:
            raise InputError("Reversed date range")
        result = check(args.register, args.awards, args.notices, args.previous, args.start, args.end)
    except InputError as exc:
        code, message = 2, str(exc)
    except OSError:
        code, message = 2, "Cannot open an input CSV. Check the supplied local paths."
    except (UnicodeError, csv.Error):
        code, message = 6, "Expected well-formed UTF-8 CSV files."
    except ValueError as exc:
        code, message = 6, str(exc)
    else:
        meta["latest_data"] = result["report_date"]
        if args.json:
            print(json.dumps(result_envelope([result], meta), indent=2))
        else:
            print("MBIE report", result["report_date"])
            for key, count in sorted(result["counts"].items()):
                print(key, count)
            for item in result["review"]:
                print(item["reference"], item["reason"], item.get("rfx", ""), item.get("candidates", ""))
        return 0
    if "--json" in sys.argv:
        print(json.dumps(error_envelope(code, message, meta), indent=2))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
