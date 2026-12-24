#!/usr/bin/env python3
"""Read hourly Brisbane City Council parking forecasts for one zone and date."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
CATALOG = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/parking-occupancy-forecasting"
OWNER = "Brisbane City Council"
BRISBANE = timezone(timedelta(hours=10))
NOTE = ("Forecast only. Unlisted hours unknown. No live spaces or parking permission. "
        "Days 1–12 are excluded due to possible day/month swaps in the API.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=150_000)


def coverage(data, today):
    meta = data["metas"]
    custom = meta["custom"]
    first = date.fromisoformat(custom["data-temporal-coverage-from-custom"])
    last = date.fromisoformat(custom["data-temporal-coverage-to-custom"])
    updated = date.fromisoformat(custom["last-updated-custom"])
    if first > last or updated > today or updated > last or last < today:
        raise ValueError("Invalid or expired Council forecast coverage")
    return first, last, updated


def parse(data, zone, day):
    rows, total = data["results"], data["total_count"]
    if not isinstance(rows, list) or type(total) is not int or len(rows) != total:
        raise ValueError("Incomplete records for requested zone and date")
    if not rows:
        raise Invalid("No matching zone and date. Occupancy unknown.")
    hours = Counter(r.get("hour") for r in rows if isinstance(r, dict) and type(r.get("hour")) is int)
    valid, skipped = [], []
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            skipped.append(f"row {pos}")
            continue
        hour, score = row.get("hour"), row.get("occupancy_pred")
        if (row.get("mobile_zone") != zone or row.get("date") != day
                or type(hour) is not int or hour not in range(24) or hours[hour] != 1
                or type(score) is not int or score not in range(6)):
            skipped.append(f"row {pos}" + (f" hour {hour}" if type(hour) is int else ""))
            continue
        valid.append(dict(mobile_zone=zone, date=day, hour=hour, occupancy_pred=score))
    return sorted(valid, key=lambda r: r["hour"]), skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--zone", required=True, help="seven-digit mobile payment zone")
    parser.add_argument("--date", required=True, help="Brisbane date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    url = CATALOG
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{7}", args.zone):
            raise Invalid("Supply the seven-digit mobile payment zone")
        try:
            day = date.fromisoformat(args.date)
            if args.date != day.isoformat():
                raise ValueError
        except ValueError:
            raise Invalid("Supply a date in YYYY-MM-DD format") from None
        today = today or datetime.now(BRISBANE).date()
        if day < today:
            raise Invalid("Past forecasts are not supported")
        data = fetch(CATALOG)
        first, last, updated = coverage(data, today)
        if not first <= day <= last:
            raise Invalid(f"Outside published coverage {first} to {last}. Occupancy unknown.")
        if day.day <= 12:
            raise ValueError("Day and month may be reversed for days 1–12. Occupancy unknown.")
        fields = {f["name"]: f for f in data["fields"]}
        scale = fields["occupancy_pred"]["description"]
        if (not all(t in scale for t in ("range 0-5", "1 is low occupancy", "5 is high occupancy",
                                        "0 = not available")) or "Brisbane time" not in fields["hour"]["description"]):
            raise ValueError("Unrecognised score or time definition")
        default = data["metas"]["default"]
        if default["license"] != "CC BY 4.0" or not default["attributions"]:
            raise ValueError("Changed licence or attribution")
        licence = " ".join(default["attributions"]) + ". " + default["license"]
        query = {"where": f"mobile_zone='{args.zone}' AND date=date'{day}'", "order_by": "hour", "limit": 100}
        url += "/records?" + urlencode(query)
        records, skipped = parse(fetch(url), args.zone, args.date)
        meta = provenance(url, OWNER, licence=licence, latest_data=updated.isoformat())
        meta.update(catalog_url=CATALOG, timezone="Australia/Brisbane", coverage_from=str(first),
                    coverage_to=str(last), scale=scale, warning=NOTE, total=len(records) + len(skipped),
                    returned=len(records), skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped), paging_complete=True)
        if not records:
            return error_envelope(6, "No verified hourly scores", meta)
        return result_envelope(records, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['total']} published records, hourly start in Brisbane AEST (UTC+10)")
        print(NOTE, m["scale"], sep="\n")
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print("{mobile_zone} | {date} {hour:02d}:00 | {occupancy_pred}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
