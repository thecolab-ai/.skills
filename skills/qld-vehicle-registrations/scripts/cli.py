#!/usr/bin/env python3
"""Read Queensland vehicle registration transaction counts by fuel."""
import argparse
import time
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.qld.gov.au"
API = "https://www.data.qld.gov.au/api/3/action/"
NAME = "vehicle-registration-new-and-transfers-test"
CATALOGUE = API + "package_show?id=" + NAME
OWNER = "Queensland Department of Transport and Main Roads"
KINDS = {"Registration New", "Registration Transfer"}
FILE = r"Vehicle Regi(?:st)?ration New and Transferred Vehicle Details - (\d{4}) -\s*File (\d+)"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=10, max_bytes=500_000, same_page=True))
    if data["success"] is not True or "error" in data:
        raise ValueError("Queensland Open Data query failed")
    return data["result"]


def parts(package, year):
    if (package["name"] != NAME or package["private"] is not False
            or package["license_id"] != "CC-BY-4.0"):
        raise ValueError("Unexpected Queensland dataset or licence")
    if not package["resources"] or len(package["resources"]) != package["num_resources"]:
        raise ValueError("Incomplete Queensland file list")
    resources = {}
    for item in package["resources"]:
        if str(year) not in item["name"]:
            continue
        match = re.fullmatch(FILE, item["name"])
        if not match or match[1] != str(year) or match[2] in resources:
            raise ValueError("Unrecognised or duplicate file for this year")
        key = item["id"]
        if item["datastore_active"] is not True or not re.fullmatch(
                r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", key):
            raise ValueError("Invalid or inactive registration file")
        resources[match[2]] = key
    if not resources:
        raise InputError("Year unavailable in the published files")
    if set(resources) != {"1", "2"} or resources["1"] == resources["2"]:
        raise ValueError("Expected two distinct annual files")
    return [resources["1"], resources["2"]]


def query(resource):
    # Only the validated CKAN resource UUID is interpolated.
    sql = ('SELECT "TRANSACTION_TYPE","FUEL_TYPE",min("RECORD_DATE") as start,'
           'max("RECORD_DATE") as finish,count(*) as transactions,sum(count(*)) over () as total '
           f'FROM "{resource}" GROUP BY "TRANSACTION_TYPE","FUEL_TYPE" '
           f'UNION ALL SELECT NULL,NULL,NULL,NULL,0,0 WHERE NOT EXISTS (SELECT 1 FROM "{resource}") '
           'LIMIT 100')
    return API + "datastore_search_sql?" + urlencode({"sql": sql})


def aggregate(records, year):
    if not isinstance(records, list) or not 1 <= len(records) < 100:
        raise ValueError("Malformed or possibly truncated grouping")
    groups = {}
    if (len(records) == 1 and all(records[0][key] is None for key in ("TRANSACTION_TYPE", "FUEL_TYPE", "start", "finish"))
            and all(type(records[0][key]) is int and records[0][key] == 0 for key in ("transactions", "total"))):
        return groups
    total = records[0]["total"]
    for row in records:
        kind, fuel = row["TRANSACTION_TYPE"], row["FUEL_TYPE"]
        count = row["transactions"]
        if (kind not in KINDS or not isinstance(fuel, str) or not fuel.strip()
                or (kind, fuel) in groups or type(count) is not int or count <= 0
                or type(row["total"]) is not int or row["total"] != total):
            raise ValueError("Invalid registration group or count")
        start, end = [datetime.strptime(row[k], "%Y-%m-%dT00:00:00").date() for k in ("start", "finish")]
        if not start.year == end.year == year or start > end:
            raise ValueError("Transaction outside requested year")
        groups[kind, fuel] = dict(transaction_type=kind, fuel_type=fuel, transactions=count,
                                  first_record=start.isoformat(), last_record=end.isoformat())
    if sum(g["transactions"] for g in groups.values()) != total or {k for k, _ in groups} != KINDS:
        raise ValueError("Incomplete transaction totals")
    return groups


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, help="published calendar year from 2017")
    parser.add_argument("--json", action="store_true")
    url = CATALOGUE

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        else:
            print(message, file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if not 2017 <= args.year <= 9999:
            raise InputError("Choose a published year from 2017")
        ids = parts(fetch(CATALOGUE), args.year)
        groups = {}
        sources = []
        for resource in ids:
            url = query(resource)
            time.sleep(10)
            batch = aggregate(fetch(url)["records"], args.year)
            sources.append(url)
            for key, row in batch.items():
                if key in groups:
                    old = groups[key]
                    row["transactions"] += old["transactions"]
                    row["first_record"] = min(old["first_record"], row["first_record"])
                    row["last_record"] = max(old["last_record"], row["last_record"])
                groups[key] = row
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return fail(6, f"Invalid Queensland registration data: {exc}")

    rows = [groups[k] for k in sorted(groups)]
    first = min((r["first_record"] for r in rows), default=None)
    last = max((r["last_record"] for r in rows), default=None)
    meta = provenance(CATALOGUE, OWNER, licence="CC BY 4.0", latest_data=last)
    scope = "Published records only. Calendar year coverage unverified."
    if not rows:
        scope = "No transactions listed in the published files. Calendar year coverage unknown."
    elif first[5:7] != "01" or last[5:7] != "12":
        scope = "Partial calendar year. Published records only."
    meta.update(first_record=first, year=args.year, scope=scope, queries=sources, paging_complete=True,
                groups=len(rows), total_transactions=sum(r["transactions"] for r in rows))
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"{OWNER} | {first or 'unknown'} to {last or 'unknown'} | {scope}")
        print(f"{meta['total_transactions']:,} transactions, {len(rows)} groups across both files")
        for r in rows:
            print(f"{r['transaction_type']:22} {r['fuel_type']:22} {r['transactions']:8,}")
        print(f"{CATALOGUE} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
