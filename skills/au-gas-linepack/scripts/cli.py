#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-linepack."""
from __future__ import annotations

import html, re, unicodedata
import argparse
from collections import Counter, defaultdict
import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBLinepackCapacityAdequacyFuture.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
FLAGS = ("GREEN", "AMBER", "RED")
HEADER = ["FacilityName", "FacilityId", "FacilityType", "GasDate", "Flag", "Description", "LastUpdated"]
# Check for entire facilities missing from the otherwise regular three-day file.
FACILITIES = set("""
580010 540093 640013 640007 540077 540071 540047 580020 523202 530030 540096 540059 520090 540098
520054 540097 520047 540055 540092 530071 523209 540061 535023 550054 550050 530061 580100 520053
580050 550052 530060 544279 580070 540058 540057 540102 640012 640009 540110 550061 550060 580237
540103 540060 523201 580210 570050 532005 530110 544280 540045 540046 540091 580030
""".split())
WARNING = ("Reported flags only. Read comments and update times. Older submissions can appear on new "
           "gas days. Fresh confirmation and available capacity unknown.")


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


def parse(text, now):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected linepack CSV header or encoding")
    candidates, skipped = [], []
    for fields in reader:
        name, fid, kind, raw = fields[:4] + ["?"] * max(0, 4 - len(fields))
        source = f"line {reader.line_num} {name} ({fid}) day {raw}"
        try:
            if len(fields) != len(HEADER) or any("\ufffd" in value for value in fields):
                raise ValueError("Invalid CSV fields")
            flag, description, last = fields[4:]
            day = timestamp(raw).date()
            updated = timestamp(last)
            if fid not in FACILITIES or not name.strip() or kind not in ("PIPE", "COMPRESSOR", "PROD"):
                raise ValueError("Unknown linepack facility")
            if flag not in FLAGS or updated > now:
                raise ValueError("Unexpected flag or future update")
        except ValueError as exc:
            skipped.append(f"{source} ({exc})")
            continue
        row = dict(facility_id=fid, name=name, facility_type=kind, gas_day=day.isoformat(),
                   flag=flag, comment=description.strip() or None, last_updated=updated.isoformat(),
                   older_than_48h=now - updated > timedelta(hours=48))
        candidates.append((fid, day, source, row))
    if not candidates and not skipped and text.endswith("\n"):
        return [], [], []
    # A bad date in one submission must not shift the three-day window.
    slots = Counter((fid, day) for fid, day, _, _ in candidates)
    counts = Counter(day for _, day in slots).most_common()
    days = sorted(day for day, _ in counts[:3])
    if (len(days) != 3 or (days[-1] - days[0]).days != 2 or days[0] > now.date()
            or (len(counts) > 3 and counts[2][1] == counts[3][1])):
        raise ValueError("Future or incomplete gas day window")
    if len(candidates) + len(skipped) < len(FACILITIES) * 3 or {c[0] for c in candidates} != FACILITIES:
        raise ValueError("Incomplete three-day linepack outlook or changed facility list")
    # A day can corroborate an identity once, and only if all its names and types agree.
    by_day = defaultdict(set)
    for fid, day, _, row in candidates:
        if day in days:
            by_day[fid, day].add((fid, row["name"], row["facility_type"]))
    identities = Counter(identity for choices in by_day.values() if len(choices) == 1 for identity in choices)
    rows = []
    for fid, day, source, row in candidates:
        if day not in days or slots[fid, day] > 1:
            skipped.append(source + " (unexpected or duplicate day)")
        elif identities[fid, row["name"], row["facility_type"]] < 2:
            skipped.append(source + " (unconfirmed identity)")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable linepack records")
    order = {fid: i for i, fid in enumerate(dict.fromkeys(r["facility_id"] for r in rows))}
    rows.sort(key=lambda r: (order[r["facility_id"]], r["gas_day"]))
    return rows, days, skipped


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gas Bulletin Board linepack flags", allow_abbrev=False)
    parser.add_argument("--facility", help="exact facility name or numeric ID")
    parser.add_argument("--day", help="gas day YYYY-MM-DD within the outlook")
    parser.add_argument("--flag", type=str.upper, choices=FLAGS, help="filter individual gas days")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-linepack: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.day is not None:
            try:
                if datetime.strptime(args.day, "%Y-%m-%d").date().isoformat() != args.day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD") from None
        term = plain(args.facility) if args.facility is not None else None
        if term == "":
            raise InputError("Supply a facility name or ID")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=12, max_bytes=300_000,
                                             allowed_hosts={"nemweb.com.au"})
        if final != SOURCE_URL:
            raise ValueError("Unexpected report redirect")
        text = body.decode("utf-8-sig", "replace")
        records, days, skipped = parse(text, now())
        if not records:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            meta.update(total=0, returned=0, complete=False,
                        warning="No linepack flags listed. Coverage and conditions unknown. " + WARNING)
            if args.json:
                print(json.dumps(result_envelope([], meta)))
            else:
                print(meta["warning"], SOURCE_URL, "retrieved", meta["retrieved_at"])
            return 0
        selected = [r for r in records if term is None or term in (r["facility_id"], plain(r["name"]))]
        if args.day is not None:
            if args.day not in {day.isoformat() for day in days}:
                raise InputError(f"Choose a gas day from {days[0]} to {days[-1]}")
            selected = [r for r in selected if r["gas_day"] == args.day]
        if not selected and not skipped:
            raise InputError("Facility absent. Use the exact name or ID from the full report.")
        if args.flag:
            selected = [r for r in selected if r["flag"] == args.flag]
        if not selected and skipped:
            raise ValueError("No verified match in incomplete outlook. " + " | ".join(skipped))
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
                facilities=len(FACILITIES), complete=not skipped, skipped=skipped, warning=WARNING)
    if skipped:
        meta["warning"] += f" Partial outlook. Skipped {len(skipped)} rows. " + " | ".join(skipped)
    if not selected:
        period = args.day or "this three-day selection"
        meta["warning"] += f" No {args.flag} flags in {period}. Conditions unknown."
    if days[0] < (now() - timedelta(hours=6)).date():
        meta["warning"] += " Stale outlook. Current flags unknown."
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        coverage = "partial" if skipped else "complete"
        print(f"AEMO linepack outlook {days[0]} to {days[-1]} | {len(selected)} of {len(records)} "
              f"rows across {len(FACILITIES)} listed facilities, {coverage} file")
        print(meta["warning"])
        print("Facility | ID | Type | Gas day | Flag | Last updated AEST | Comment")
        for r in selected:
            age = " (over 48h old)" if r["older_than_48h"] else ""
            print(f"{r['name']} | {r['facility_id']} | {r['facility_type']} | {r['gas_day']} | "
                  f"{r['flag']} | {r['last_updated']}{age} | {r['comment'] or '-'}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
