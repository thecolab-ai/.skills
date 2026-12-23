#!/usr/bin/env python3
"""Find Australian Superchargers listed OPEN by Supercharge.info."""
import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "supercharge.info"
URL = "https://supercharge.info/service/supercharge/allSites"
OWNER = "Supercharge.info"
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
EXCLUDED = {"PERMIT", "CLOSED_PERM", "CLOSED_TEMP", "PLAN", "VOTING", "CONSTRUCTION"}
SCOPE = "Community directory only. Live availability and record freshness unknown."


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def label(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing site label")
    return text.strip()


def positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Expected a positive site value")
    return value


def coordinate(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Invalid Australian site coordinate")
    return value


def parse(data):
    if not isinstance(data, list):
        raise ValueError("Expected a site directory")
    sites = {}
    for item in data:
        address = item["address"]
        if label(address["country"]) != "Australia":
            continue
        if item["status"] in EXCLUDED:
            continue
        if item["status"] != "OPEN":
            raise ValueError("Unrecognised Australian site status")
        key = positive(item["id"])
        state = label(address["state"]).upper()
        if key in sites or state not in STATES or type(item["otherEVs"]) is not bool:
            raise ValueError("Duplicate site, invalid state or missing access flag")
        gps = item["gps"]
        row = dict(id=key, name=label(item["name"]), state=state, city=label(address["city"]),
                   street=label(address["street"]), directory_status="OPEN",
                   date_opened=date.fromisoformat(label(item["dateOpened"])).isoformat(),
                   stalls=positive(item["stallCount"]), max_power_kw=positive(item["powerKilowatt"]),
                   other_evs=item["otherEVs"], longitude=coordinate(gps["longitude"], 110, 155),
                   latitude=coordinate(gps["latitude"], -45, -9))
        for source, field in (("hours", "hours"), ("accessNotes", "access_notes"),
                              ("addressNotes", "address_notes")):
            row[field] = label(item[source]) if item.get(source) is not None else None
        sites[key] = row
    if not sites:
        raise ValueError("No open Australian sites in directory")
    return sorted(sites.values(), key=lambda row: (row["state"], row["name"]))


def matches(row, args):
    if args.state and row["state"] != args.state:
        return False
    if args.other_evs and not row["other_evs"]:
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["longitude"] <= east and south <= row["latitude"] <= north
    return True


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", choices=STATES, type=str.upper)
    parser.add_argument("--other-evs", action="store_true", help="require the Other EVs OK flag")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)

    def fail(code, message, retry=None):
        if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
        else:
            print(message, file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))
    try:
        sites = parse(nzfetch.fetch_json(URL, timeout=15, allowed_hosts=[HOST], max_bytes=16_000_000))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return fail(6, f"Invalid Supercharge.info directory: {exc}")

    rows = [r for r in sites if matches(r, args)]
    if not rows:
        return fail(2, "No listed OPEN sites match. Coverage unknown.")
    meta = provenance(URL, OWNER)
    meta.update(total_open_au=len(sites), returned=len(rows), scope=SCOPE, paging="single directory",
                latest_opening=max(r["date_opened"] for r in rows))
    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif args.json or "--format" in argv or "--format=json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"{OWNER} | {len(rows)} of {len(sites)} listed OPEN in Australia")
        print(SCOPE)
        for row in rows:
            print(f"{row['name']} | {row['street']}, {row['city']} | opened {row['date_opened']}")
            print(f"  {row['stalls']} stalls, max {row['max_power_kw']} kW, Other EVs OK flag {row['other_evs']}")
            for field in ("hours", "access_notes", "address_notes"):
                if row[field]:
                    print(f"  {field.replace('_', ' ')} - {row[field]}")
        print(f"{URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
