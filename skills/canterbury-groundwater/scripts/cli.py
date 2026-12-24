#!/usr/bin/env python3
"""Read the public water level CSV for one Environment Canterbury well."""
import argparse
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ecan.govt.nz/data/well-search"
OWNER = "Environment Canterbury"
TERMS = "Personal, informational and non-commercial purposes only unless authorised in writing."
ZONE = "Pacific/Auckland"
COLUMNS = ["date_read", "depth_to_water", "DepthToWaterTypeName"]
NOTE = ("Metres relative to the measuring point (MP), negative below and positive above. "
        "Dates only. Readings older than 45 days marked stale. CSV rows may include "
        "additional recorded observations beyond the well summary count.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(body, well, today):
    rows = csv.reader(io.StringIO(body.removeprefix("\ufeff")), strict=True)
    if next(rows, []) != ["Well Number", well]:
        raise ValueError("Missing or mismatched well number")
    reference = next(rows, [])
    if reference == COLUMNS and not list(rows):
        raise Invalid("No matching water level record for this well number")
    if len(reference) != 1 or not re.fullmatch(
            r"Readings are from Measuring Point to water level\. Ground level is \d+(?:\.\d+)?m (?:above|below) MP",
            reference[0]):
        raise ValueError("Unknown measuring point or units")
    if next(rows, []) != COLUMNS:
        raise ValueError("Changed water level columns")
    results, omitted = [], []
    for row in rows:
        if not row:
            continue
        try:
            if len(row) != 3:
                raise ValueError
            stamp, value, method = (field.strip() for field in row)
            day = datetime.strptime(stamp, "%d %b %Y").date()
            if day > today or not re.fullmatch(r"[+-]?\d{1,6}(?:\.\d+)?", value):
                raise ValueError
        except ValueError:
            omitted.append(rows.line_num)
            continue
        age = (today - day).days
        results.append(dict(date=day.isoformat(), level_m=float(value),
                            measurement_type=method if method and "\ufffd" not in method else None,
                            age_days=age, stale=age > 45))
    if not results:
        if omitted:
            raise ValueError("No verifiable water level readings")
        raise Invalid("No water level readings published for this well")
    results.sort(key=lambda r: r["date"], reverse=True)
    return reference[0], results, omitted


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("well", help="Well number, e.g. M35/2960")
    parser.add_argument("--limit", type=int, default=10, help="Newest readings to return (default 10)")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        well = args.well.strip().upper()
        if not re.fullmatch(r"[A-Z]{1,2}[0-9]{2}/[0-9]{1,6}", well) or args.limit < 1:
            raise Invalid("Use a well number like M35/2960 and a positive limit")
        url = BASE + "/downloadwelldata/" + well.replace("/", "_")
        body = nzfetch.fetch_text(url, timeout=15, max_bytes=4_000_000, allowed_hosts={"www.ecan.govt.nz"})
        reference, rows, omitted = parse(body, well, datetime.now(ZoneInfo(ZONE)).date())
        selected = rows[:args.limit]
        meta = provenance(url, OWNER, licence=TERMS, latest_data=rows[0]["date"])
        meta.update(well=well, reference=reference, time_zone=ZONE, note=NOTE,
                    total=len(rows) + len(omitted), returned=len(selected), paging_complete=True,
                    limited=len(selected) < len(rows), omitted_count=len(omitted), omitted_lines=omitted,
                    partial=bool(omitted) or any(r["measurement_type"] is None for r in selected))
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Water level download unavailable: {exc}", exc.retry_after
    except (ValueError, csv.Error) as exc:
        code, message, retry = 6, f"Could not verify water level download: {exc}", None
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS), retry_after=retry)


def display(payload):
    meta = payload["meta"]
    print(OWNER, meta["well"], meta["source_url"], "retrieved", meta["retrieved_at"])
    print(TERMS, meta["reference"])
    print(meta["returned"], "of", meta["total"], "CSV observations.", ZONE, NOTE)
    if meta["partial"]:
        print("Partial results. Latest usable reading shown first. Omitted lines:", meta["omitted_lines"])
    for row in payload["results"]:
        print(row["date"], row["level_m"], "m", row["measurement_type"] or "type unknown",
              row["age_days"], "days old", "stale" if row["stale"] else "")


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["source_url"], data["meta"]["retrieved_at"], file=sys.stderr)
    else:
        display(data)
    sys.exit(data.get("error", {}).get("code", 0))
