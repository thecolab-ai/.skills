#!/usr/bin/env python3
"""Canonical Python CLI for au-grid-emissions."""
from __future__ import annotations

import argparse
import html
import unicodedata
import csv
import io
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/CDEII/CO2EII_SUMMARY_RESULTS.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def region_id(value):
    states = {"new south wales": "NSW1", "queensland": "QLD1", "south australia": "SA1",
              "tasmania": "TAS1", "victoria": "VIC1"}
    key = plain(value)
    code = states.get(key, key.replace(" ", "").upper())
    return code + "1" if code + "1" in REGIONS else code


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
REGIONS = ("NEM", "NSW1", "QLD1", "SA1", "TAS1", "VIC1")
HEADER = ["I", "CO2EII", "PUBLISHING", "1", "CONTRACTYEAR", "WEEKNO", "SETTLEMENTDATE",
          "REGIONID", "TOTAL_SENT_OUT_ENERGY", "TOTAL_EMISSIONS", "CO2E_INTENSITY_INDEX"]


def parse(text, now):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (len(rows) < 4 or rows[0][:5] != ["C", "SETP.WORLD", "CO2EII_RESULTS_SUMMARY", "AEMO", "PUBLIC"]
            or rows[1] != HEADER or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError("Wrong or incomplete CDEII report")
    issued = datetime.strptime(" ".join(rows[0][5:7]), "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
    if issued > now:
        raise ValueError("Future CDEII report")
    days, skipped, seen = {}, [], set()
    for line, row in enumerate(rows[2:-1], 3):
        if row[:4] != ["D", *HEADER[1:4]]:
            raise ValueError("Unexpected CDEII table or version")
        region = row[7] if len(row) > 7 else "?"
        try:
            day = datetime.strptime(row[6] if len(row) > 6 else "", "%Y/%m/%d 00:00:00").date()
            if day >= issued.date():
                raise ValueError
        except ValueError:
            skipped.append(f"line {line} {region} invalid date")
            continue
        records = days.setdefault(day, {})
        label = f"{day} {region}"
        if label in seen:
            if records.pop(region, None) is not None:
                skipped.append(label)
            skipped.append(f"{label} duplicate line {line}")
            continue
        seen.add(label)
        if (len(row) != len(HEADER) or region not in REGIONS
                or not re.fullmatch(r"[0-9]{4}", row[4]) or not re.fullmatch(r"[0-9]{1,2}", row[5])
                or not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v) for v in row[8:])):
            skipped.append(f"{label} line {line}")
            continue
        records[region] = dict(settlement_date=day.isoformat(), contract_year=int(row[4]),
                               week=int(row[5]), region=region, sent_out_mwh=row[8],
                               emissions_t_co2e=row[9], intensity_t_co2e_per_mwh=row[10])
    first, last = min(days), max(days)
    if (first.weekday() != 6 or last.weekday() != 5 or len(days) != (last - first).days + 1
            or len(days) > 53 * 7 or not 1 <= (issued.date() - last).days <= 9):
        raise ValueError("Missing or outdated settlement weeks")
    missing = []
    for day, group in days.items():
        week = (day - first).days // 7 + 1
        for region, row in list(group.items()):
            if row["week"] != week or row["contract_year"] != (first + timedelta(days=6)).year:
                skipped.append(f"{day} {region} inconsistent billing week or year")
                del group[region]
        if not group:
            raise ValueError(f"No valid CDEII data for {day}")
        missing.extend(f"{day} {region}" for region in REGIONS if region not in group)
    return days, issued, len(rows) - 3, skipped, missing


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO daily electricity generation intensity", allow_abbrev=False)
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--week", type=int, help="billing week in this file, daily records")
    period.add_argument("--day", help="settlement date YYYY-MM-DD (default latest published)")
    parser.add_argument("--region", type=region_id, choices=REGIONS, help="default NEM and all five regions")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-grid-emissions: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        day = None
        if args.day is not None:
            try:
                day = datetime.strptime(args.day, "%Y-%m-%d").date()
                if day.isoformat() != args.day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --day YYYY-MM-DD")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=500_000,
                                             allowed_hosts={"nemweb.com.au"})
        target = urlsplit(final)
        if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != "nemweb.com.au"
                or unquote(target.path).lower().removesuffix("/") != urlsplit(SOURCE_URL).path.lower()):
            raise ValueError("Unexpected report redirect")
        if target.query:
            raise ValueError("Unexpected query in source redirect")
        text = body.decode("utf-8-sig", "replace")
        days, issued, total, skipped, missing = parse(text, now())
        first, last = min(days), max(days)
        if args.week is not None:
            if not 1 <= args.week <= len(days) // 7:
                raise InputError(f"Choose a billing week from 1 to {len(days) // 7}")
            dates = sorted(days)[(args.week - 1) * 7:args.week * 7]
        else:
            if day and day not in days:
                raise InputError(f"Choose a settlement date from {first} to {last}")
            dates = [day or last]
        selected = [days[d][region] for d in dates for region in REGIONS
                    if region in days[d] and args.region in (None, region)]
        if not selected:
            raise ValueError(f"No verified {args.region} data for the requested period")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=last.isoformat())
    meta.update(issued_at=issued.isoformat(), first_day=first.isoformat(), total=total, returned=len(selected),
                complete=not (skipped or missing), skipped=len(skipped), skipped_rows=skipped, missing=missing)
    if not meta["complete"]:
        meta["warning"] = (f"Partial file. Skipped {len(skipped)} rows: {', '.join(skipped) or 'none'}. "
                           f"Unavailable ({len(missing)}): {', '.join(missing) or 'none'}.")
    if now() - issued > timedelta(days=10):
        meta["warning"] = "Stale report, issued over ten days ago. Recent weeks may be missing. " + meta.get("warning", "")
    if args.json:
        print(json.dumps(result_envelope(selected, meta), indent=2))
    else:
        if meta.get("warning"):
            print(meta["warning"])
        period_label = str(dates[0]) if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
        print(f"AEMO generation CDEII for {period_label} AEST | contract {selected[0]['contract_year']}, "
              f"week {selected[0]['week']} | issued {issued.isoformat()}")
        print(f"{len(selected)} of {meta['total']} rows, file {first} to {last}")
        print("Settlement date | Region | Sent out MWh | Emissions t CO2-e | Intensity t CO2-e/MWh")
        for r in selected:
            print(f"{r['settlement_date']} | {r['region']} | {r['sent_out_mwh']} | {r['emissions_t_co2e']} | "
                  f"{r['intensity_t_co2e_per_mwh']}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
