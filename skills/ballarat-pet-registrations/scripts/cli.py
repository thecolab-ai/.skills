#!/usr/bin/env python3
"""Read recorded annual Ballarat cat and dog registrations for one suburb."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.ballarat.vic.gov.au"
API = "https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/annual-animal-registrations-by-suburb"
EXPORT = API + "/exports/json"
ZONE = "Australia/Melbourne"
NOTE = ("Council registration counts only. Periods typically begin in mid-April. "
        "The latest year may be incomplete. Missing counts and omitted years are unknown, never assumed zero.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(data, count, through):
    if type(count) is not int or count < 1 or not isinstance(data, list) or len(data) != count:
        raise ValueError("Empty or incomplete registration export")
    valid, skipped = [], []
    for pos, raw in enumerate(data, 1):
        try:
            year, suburb, animal, n = raw["year"], raw["suburb"], raw["animal"], raw["count"]
            if (not re.fullmatch(r"[0-9]{4}", year) or not 1900 <= int(year) <= through
                    or not isinstance(suburb, str) or not suburb.strip() or "\ufffd" in suburb
                    or animal not in ("Cat", "Dog") or type(n) is not int or n < 0):
                raise ValueError
            valid.append((pos, (suburb.strip().casefold(), year, animal), raw))
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
    counts = Counter(key for _, key, _ in valid)
    grouped = {}
    for pos, key, raw in valid:
        if counts[key] > 1:
            skipped.append(pos)
            continue
        suburb, year, animal = key
        row = grouped.setdefault((suburb, year), dict(suburb=raw["suburb"].strip(), year=year, cats=None, dogs=None))
        row["cats" if animal == "Cat" else "dogs"] = raw["count"]
    if not grouped:
        raise ValueError("No verifiable registration counts")
    return grouped, sorted(skipped)


def get(url):
    return nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)


def read(argv):
    meta = provenance(EXPORT, "City of Ballarat", licence="CC BY 3.0 Australia")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--suburb", required=True, help="Exact suburb name")
        parser.add_argument("--year", help="Registration year YYYY, omit for all listed years")
        parser.add_argument("--json", action="store_true", help="JSON is the default output")
        args = parser.parse_args(argv)
        term = " ".join(args.suburb.split()).casefold()
        if not term or (args.year is not None and not re.fullmatch(r"[0-9]{4}", args.year)):
            raise Invalid("Supply a suburb and optionally a four-digit year")
        info = get(API)
        if info["dataset_id"] != "annual-animal-registrations-by-suburb":
            raise ValueError("Unexpected register")
        source = info["metas"]["default"]
        stamp = source["modified"]
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|\+00:00)", stamp):
            raise ValueError("Unexpected update time")
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        zone = ZoneInfo(ZONE)
        now = datetime.now(timezone.utc)
        if modified > now:
            raise ValueError("Future register timestamp")
        grouped, skipped = parse(get(EXPORT), source["records_count"], modified.astimezone(zone).year)
        newest = max(year for _, year in grouped)
        found = [row for (suburb, year), row in grouped.items() if suburb == term and (not args.year or year == args.year)]
        found.sort(key=lambda row: row["year"], reverse=True)
        for row in found:
            row["latest_year"] = row["year"] == newest
            row["missing_counts"] = [k for k in ("cats", "dogs") if row[k] is None]
        stale = int(newest) < now.astimezone(zone).year - 1
        meta.update(latest_data=stamp, metadata_url=API, time_zone=ZONE, latest_registration_year=newest,
                    register_rows=source["records_count"], returned_years=len(found), paging_complete=True,
                    skipped_count=len(skipped), skipped_positions=skipped, older_than_previous_year=stale, note=NOTE,
                    partial=bool(skipped or stale or any(r["latest_year"] or r["missing_counts"] for r in found)))
        if not found:
            raise Invalid("No matching verified registrations. Check suburb and year. Counts unknown.")
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify Ballarat animal registrations: {exc}", meta)


if __name__ == "__main__":
    data = read(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
