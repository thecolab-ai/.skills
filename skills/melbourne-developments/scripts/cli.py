#!/usr/bin/env python3
"""Find major development records in the City of Melbourne."""
import re
import html
import unicodedata
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
DATASET = "development-activity-monitor"
SOURCE = f"https://{HOST}/explore/dataset/{DATASET}/"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
ZONE = "Australia/Melbourne"
TEXT = ("data_format", "development_key", "status", "clue_small_area", "street_address")
COUNTS = ("floors_above", "resi_dwellings", "student_accommodation_units", "hotels_serviced_apartments",
          "office_flr", "retail_flr", "car_spaces", "bike_spaces")
FIELDS = TEXT + COUNTS + ("year_completed", "town_planning_application", "geopoint")
EXPORT = API + "/exports/json?" + urlencode({"select": ",".join(FIELDS)})
STAGES = ("APPLIED", "APPROVED", "UNDER CONSTRUCTION", "COMPLETED")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def term(value):
    if not plain(value):
        raise InputError("Supply a non-empty search term")
    return plain(value)


def query(argv, year):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--address", type=term, help="part of the site address")
    p.add_argument("--area", type=term, help="CLUE small area")
    p.add_argument("--stage", type=str.upper, choices=STAGES)
    p.add_argument("--completed", type=int, help="completion year")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")
    add_spatial_arguments(p)
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 200:
        raise InputError("Use a limit of 1–200")
    if args.completed is not None and (not 2002 <= args.completed <= year or args.stage not in (None, "COMPLETED")):
        raise InputError("Provide a completion year from 2002 through this year with no conflicting stage")
    if not any((args.address, args.area, args.stage, args.completed, args.bbox)):
        raise InputError("Specify an address, area, stage, completion year or map box")
    return args


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=3_000_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def load(meta, now, year):
    info = fetch(API)
    d = info["metas"]["default"]
    n = d["records_count"]
    stamp = datetime.fromisoformat(d["data_processed"].replace("Z", "+00:00"))
    if (info["dataset_id"] != DATASET or type(n) is not int or n < 0 or stamp.utcoffset() is None
            or stamp > now + timedelta(minutes=5)):
        raise ValueError("Invalid City catalogue identity, count or date")
    meta.update(latest_data=stamp.isoformat(), source_rows=n, stale=now - stamp > timedelta(days=180))
    if meta["stale"]:
        meta["warnings"].append("Export processed over 180 days ago. Recent activity may be missing.")
    rows = fetch(EXPORT)
    if not isinstance(rows, list) or len(rows) != n:
        raise ValueError("Export size differs from catalogue")
    keys = set()
    for r in rows:
        if not isinstance(r, dict) or any(not r[k].strip() for k in TEXT):
            raise ValueError("Missing development information")
        if r["development_key"] in keys or r["status"] not in STAGES:
            raise ValueError("Repeated key or changed stage")
        keys.add(r["development_key"])
        completed = r["year_completed"]
        if r["status"] == "COMPLETED":
            if not (completed.isdecimal() and len(completed) == 4 and 2002 <= int(completed) <= year):
                raise ValueError("Unexpected completion year")
        elif completed is not None:
            raise ValueError("Completion year conflicts with stage")
        for field in COUNTS:
            if r[field] is not None and (type(r[field]) is not int or r[field] < 0):
                raise ValueError(f"Unexpected {field}")
        ref = r["town_planning_application"]
        if ref in ("0", "", None):
            r["town_planning_application"] = None
        elif not isinstance(ref, str):
            raise ValueError("Invalid planning reference")
        point = r["geopoint"]
        if not (144 < point["lon"] < 146 and -39 < point["lat"] < -37):
            raise ValueError("Unexpected property point")
    return rows


def area_name(name):
    return plain(name).replace("melbourne (cbd)", "melbourne cbd")


def matches(row, args):
    if args.bbox:
        w, s, e, n = args.bbox
        point = row["geopoint"]
        if not (w <= point["lon"] <= e and s <= point["lat"] <= n):
            return False
    return ((not args.stage or args.stage == row["status"])
            and (not args.address or args.address in plain(row["street_address"]))
            and (not args.area or area_name(args.area) == area_name(row["clue_small_area"]))
            and (not args.completed or str(args.completed) == row["year_completed"]))


def feature(row):
    p = row["geopoint"]
    return dict(type="Feature", geometry=dict(type="Point", coordinates=[p["lon"], p["lat"]]),
                properties={k: v for k, v in row.items() if k != "geopoint"})


def read(argv, now=None):
    meta = provenance(SOURCE, "City of Melbourne", licence="CC BY 4.0")
    meta.update(time_zone=ZONE, export_url=EXPORT, warnings=[
        "Selected major developments only. Stages are City labels, not live verification.",
        "Records can be buildings or alternative proposals at one site. Zeros may reflect uncollected data."],
        units={"office_flr": "net lettable m²", "retail_flr": "net lettable m²",
               "student_accommodation_units": "student beds", "hotels_serviced_apartments": "rooms and serviced apartments"})
    try:
        now = now or datetime.now(timezone.utc)
        year = now.astimezone(ZoneInfo(ZONE)).year
        args = query(argv, year)
        rows = [r for r in load(meta, now, year) if matches(r, args)]
        if not meta["source_rows"]:
            meta["warnings"].append("No developments listed in this export. Current activity unknown.")
        elif not rows:
            raise InputError("No matching records in the Development Activity Monitor. Verify the area and address.")
        rows.sort(key=lambda r: (r["street_address"].casefold(), r["development_key"]))
        shown = rows[:args.limit]
        meta.update(total=len(rows), returned=len(shown), partial=len(rows) > args.limit, paging_complete=True)
        if args.format == "geojson":
            return geojson_envelope([feature(r) for r in shown], meta)
        return result_envelope(shown, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Melbourne development data: {exc}", meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Melbourne | CC BY 4.0 | {SOURCE} | retrieved {m['retrieved_at']}")
        print(f"Processed {m['latest_data']} | completion years in {ZONE}")
        print(f"{m['returned']} of {m['total']} records", "(partial)" if m["partial"] else "")
        for warning in m["warnings"]:
            print(warning)
        for r in data["results"]:
            print(r["development_key"], r["street_address"], "|", r["status"], r["year_completed"] or "")
            print(" | ".join(f"{k} {r[k] if r[k] is not None else 'unknown'} {m['units'].get(k, '')}".strip()
                             for k in COUNTS))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
