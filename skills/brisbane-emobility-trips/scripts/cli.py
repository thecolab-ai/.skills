#!/usr/bin/env python3
"""Read monthly shared e-scooter and e-bike trips in Brisbane."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/e-mobility-trip-numbers"
PUBLISHER = "Brisbane City Council"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


EXPORT = SOURCE_URL + "/exports/json?limit=-1"
FIELDS = ("trips_e_scooters", "trips_e_bikes", "trips_e_mobility")
AEST = timezone(timedelta(hours=10))


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=500000)


def months(start, end):
    first = start.year * 12 + start.month - 1
    last = end.year * 12 + end.month - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(last, first - 1, -1)]


def parse(rows, coverage, count, period):
    if not isinstance(rows, list) or not rows or len(rows) != count:
        raise ValueError("Incomplete monthly export")
    dates = [r.get("date") if isinstance(r, dict) else None for r in rows]
    freq = Counter(d for d in dates if isinstance(d, str))
    verified, skipped = {}, []
    for pos, (row, month) in enumerate(zip(rows, dates), 1):
        try:
            if month not in coverage:
                raise ValueError("Unrecognised month")
            if freq[month] != 1:
                raise ValueError("Duplicate month")
            if not all(isinstance(row[k], str) and re.fullmatch("[0-9]+", row[k]) for k in FIELDS):
                raise ValueError("Missing or invalid trip count")
            entry = {k: int(row[k]) for k in FIELDS}
            entry["date"] = month
            entry["counts_agree"] = entry[FIELDS[0]] + entry[FIELDS[1]] == entry[FIELDS[2]]
            verified[month] = entry
        except (KeyError, ValueError) as exc:
            skipped.append(dict(row=pos, month=month if isinstance(month, str) else None, reason=str(exc)))
    selected = [verified[m] for m in coverage if m.startswith(period) and m in verified]
    missing = [m for m in coverage if m not in freq]
    if not selected:
        if not any(m.startswith(period) for m in coverage):
            raise InputError(f"No records outside {coverage[-1]} to {coverage[0]}")
        raise ValueError("No verifiable trip counts for requested period")
    return selected, skipped, missing


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--period", help="YYYY or YYYY-MM in Brisbane time")
    parser.add_argument("--json", action="store_true")
    try:
        period = parser.parse_args(argv).period
        if period is not None and not re.fullmatch("[0-9]{4}(-(0[1-9]|1[0-2]))?", period):
            raise InputError("Expected YYYY or YYYY-MM")
        data = fetch(SOURCE_URL)
        info, custom = data["metas"]["default"], data["metas"]["custom"]
        if (data["dataset_id"] != "e-mobility-trip-numbers" or info["publisher"] != PUBLISHER
                or info["license"] != "CC BY 4.0" or info["timezone"] != "Australia/Brisbane"
                or custom["update-frequency-custom"] != "monthly"):
            raise ValueError("Unexpected dataset or metadata")
        credit, = info["attributions"]
        if not re.fullmatch("© Brisbane City Council [0-9]{4}", credit):
            raise ValueError("Unexpected attribution")
        today = datetime.now(AEST).date()
        start = date.fromisoformat(custom["data-temporal-coverage-from-custom"])
        end = date.fromisoformat(custom["data-temporal-coverage-to-custom"])
        updated = date.fromisoformat(custom["last-updated-custom"])
        due = date.fromisoformat(custom["update-due-custom"])
        if not start <= end <= updated <= today or due < updated:
            raise ValueError("Inconsistent coverage or update date")
        count = info["records_count"]
        rows, skipped, missing = parse(fetch(EXPORT), months(start, end), count, period or "")
        warning = "Shared devices only. Year filters show published months only."
        if today > due or (today - end).days > 62:
            warning += " Monthly series may be stale."
        if any(not r["counts_agree"] for r in rows):
            warning += " Where counts_agree is false the published combined count differs from the sum. Quote all three."
        meta = provenance(SOURCE_URL, PUBLISHER, licence=credit + ", CC BY 4.0", latest_data=end.isoformat())
        meta.update(export_url=EXPORT, coverage_from=start.isoformat(), updated=updated.isoformat(),
                    update_due=due.isoformat(), timezone=info["timezone"], total=count, returned=len(rows),
                    partial=bool(skipped or missing), skipped=skipped, skipped_count=len(skipped),
                    missing_months=missing, paging_complete=True, warning=warning)
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify council trip counts: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], SOURCE_URL)
        print("Coverage", m["coverage_from"], "to", m["latest_data"], "AEST. Updated", m["updated"],
              "due", m["update_due"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "monthly records.", m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "Missing months", m["missing_months"])
        for r in data["results"]:
            print(r["date"], "trips | e-scooters", r["trips_e_scooters"], "| e-bikes", r["trips_e_bikes"],
                  "| published combined", r["trips_e_mobility"], "| counts_agree", r["counts_agree"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
