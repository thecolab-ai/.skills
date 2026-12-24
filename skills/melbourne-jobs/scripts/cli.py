#!/usr/bin/env python3
"""Look up Melbourne CLUE jobs and establishments by census year."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
DATASET = "business-establishments-and-jobs-data-by-business-size-and-anzsic"
ZONE = "Australia/Melbourne"
CITY = "City of Melbourne (total)"
SIZES = {"non-employing": "Non employing", "small": "Small business",
         "medium": "Medium business", "large": "Large business"}
NOTE = ("Historical census of workplaces. Missing combinations are unknown. "
        "Blank job counts are withheld or unknown. Do not infer them or sum area rows for city totals.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def term(value):
    if not value.strip():
        raise InputError("Supply a non-empty search term")
    return value.strip().casefold()


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("city", "areas"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument("year", type=int)
        if name == "areas":
            cmd.add_argument("--area", type=term, help="exact CLUE small area")
        cmd.add_argument("--industry", type=term, help="part of ANZSIC industry")
        cmd.add_argument("--size", choices=SIZES)
        cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 2002 <= args.year <= datetime.now(ZoneInfo(ZONE)).year:
        raise InputError("Use a census year from 2002 through the current year")
    return args


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=1_000_000, timeout=15)


def read_year(dataset, args):
    base = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{dataset}/"
    where = f"census_year=date'{args.year}'"
    count_url = base + "records?" + urlencode(dict(where=where, limit=1))
    export_url = base + "exports/json?" + urlencode(dict(where=where))
    info = fetch(count_url)
    count = info["total_count"]
    if (type(count) is not int or count < 0 or not isinstance(info["results"], list)
            or len(info["results"]) != min(count, 1)):
        raise ValueError("Invalid annual record count")
    if not count:
        raise InputError("No CLUE data published for this year in the selected table")
    rows = fetch(export_url)
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Incomplete annual export")
    seen = set()
    for r in rows:
        area, industry, size = r["clue_small_area"], r["anzsic_industry"], r["business_size"]
        jobs, businesses = r["total_jobs"], r["total_establishments"]
        if (r["census_year"] != str(args.year) or size not in SIZES.values()
                or not all(isinstance(s, str) and s.strip() for s in (area, industry))
                or (area == CITY) != (args.command == "city")
                or type(businesses) is not int or businesses < 0
                or (jobs is not None and (type(jobs) is not int or jobs < 0))):
            raise ValueError("Unexpected group or count in annual export")
        key = (area.strip().casefold(), industry.strip().casefold(), size)
        if key in seen:
            raise ValueError("Repeated industry and business size in one area")
        seen.add(key)
    return rows, [count_url, export_url]


def matches(r, args):
    return ((not getattr(args, "area", None) or args.area == r["clue_small_area"].strip().casefold())
            and (not args.industry or args.industry in r["anzsic_industry"].casefold())
            and (not args.size or SIZES[args.size] == r["business_size"]))


def lookup(argv):
    dataset = DATASET

    def source():
        return provenance(f"https://{HOST}/explore/dataset/{dataset}/", "City of Melbourne",
                          licence="CC BY 4.0 (filtered and sorted)")

    try:
        args = query(argv)
        if args.command == "city":
            dataset += "-in-municipality"
        rows, queries = read_year(dataset, args)
        selected = [r for r in rows if matches(r, args)]
        if not selected:
            raise InputError("No published group matches. Check CLUE area, industry or size.")
        selected.sort(key=lambda r: (r["clue_small_area"], r["anzsic_industry"],
                                     list(SIZES.values()).index(r["business_size"])))
        missing = sum(r["total_jobs"] is None for r in selected)
        meta = source()
        meta.update(latest_data=str(args.year), time_zone=ZONE, queries=queries,
                    annual_rows=len(rows), total=len(selected), returned=len(selected),
                    unknown_job_counts=missing, partial=bool(missing), paging_complete=True, note=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), source())
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing time zone data for {ZONE}", source())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected CLUE reply: {exc}", source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", source(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify CLUE export: {exc}", source())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} CLUE {latest_data} | {returned} groups | {unknown_job_counts} unknown job counts".format(**meta))
        print(meta["note"])
        for r in data["results"]:
            jobs = r["total_jobs"] if r["total_jobs"] is not None else "unknown"
            print("{clue_small_area} | {anzsic_industry} | {business_size} | "
                  "{total_establishments} establishments".format(**r), "| jobs", jobs)
        print("{source_url} | retrieved {retrieved_at} | {licence}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
