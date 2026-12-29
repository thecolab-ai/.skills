#!/usr/bin/env python3
"""Look up Brisbane City Council traffic management CCTV locations."""
import argparse
import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from provenance import (add_spatial_arguments, error_envelope, geojson_envelope,
                        provenance, result_envelope)

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
DATASET = "traffic-cctv-cameras"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
PUBLISHER = "Brisbane City Council"
BRISBANE = timezone(timedelta(hours=10))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         allowed_hosts=[HOST], timeout=20, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query != requested.query):
        raise ValueError("Redirect changed the requested source or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and "metas" in data:
        if (data.get("dataset_id") != requested.path.rsplit("/", 1)[-1] or data.get("data_visible") is False
                or "error" in data or "errors" in data):
            raise ValueError("Unexpected council dataset metadata")
    return data


def label(value):
    return value.strip() if isinstance(value, str) and "\ufffd" not in value else ""


def parse_register(info, rows, today):
    if not isinstance(info, dict) or info.get("dataset_id") != DATASET:
        raise ValueError("Unexpected council dataset")
    try:
        default = info["metas"]["default"]
        custom = info["metas"]["custom"]
        count = default["records_count"]
        updated = date.fromisoformat(custom["last-updated-custom"])
        due = date.fromisoformat(custom["update-due-custom"])
        if default["publisher"] != PUBLISHER or default["license"] != "CC BY 4.0":
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError("Missing or changed council metadata")
    if updated > today or due < updated:
        raise ValueError("Inconsistent council update dates")
    if type(count) is not int or count < 0 or not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Incomplete export, check council record count")

    keys = [label(row.get("key")) if isinstance(row, dict) else "" for row in rows]
    frequencies = Counter(key.casefold() for key in keys)
    skipped = []
    cameras = []
    for index, (key, row) in enumerate(zip(keys, rows), 1):
        if not key or frequencies[key.casefold()] > 1:
            skipped.append(f"row {index} missing ID" if not key else f"row {index} duplicate {key}")
            continue
        suburb = label(row.get("suburb"))
        street = label(row.get("street_name"))
        point = row.get("geolocation")
        if isinstance(point, dict):
            lon, lat = point.get("lon"), point.get("lat")
            # A broad Brisbane region check also catches swapped axes and zeroes.
            if (street and suburb and type(lon) in (float, int) and type(lat) in (float, int)
                    and 152 < lon < 154 and -28.5 < lat < -26.5):
                cameras.append(dict(key=key, street_name=street, suburb=suburb,
                                    longitude=lon, latitude=lat))
                continue
        skipped.append(f"{key} missing or invalid location")
    if rows and not cameras:
        raise ValueError("No readable camera records")
    meta = provenance(API, PUBLISHER, licence=default["license"], latest_data=updated.isoformat())
    meta.update(update_due=due.isoformat(), overdue=today > due, total=count,
                export_complete=True, skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped) or today > due)
    return meta, cameras


def street_matches(query, label):
    query, label = plain(query), plain(label)
    if query in label:
        return True

    # The register often omits street types and sometimes reverses the
    # same pair of streets. Keep numbers and bracketed annotations in output.
    def street_name(part):
        return re.sub(r"\s+(?:street|st|road|rd|terrace|tce|avenue|ave|drive|dr)\.?$", "", part.strip())

    wanted = [street_name(part) for part in re.split(r"[/&]|\band\b", query)]
    if not all(wanted) or len(set(wanted)) != len(wanted):
        return False
    streets = set()
    for part in label.split("/"):
        streets.add(street_name(part))
        # Council also prefixes some labels with TEMP or TEMP REMOVED.
        part = re.sub(r"^temp (?:removed )?", "", part.strip())
        bare = re.split(r"\s+(?:\d+(?:ways)?\b|\[|\(|ped(?:estrian)?\b|midblock\b|fixed\b)",
                        part, maxsplit=1)[0]
        streets.add(street_name(bare))
    return all(name in streets for name in wanted)


def search(args):
    info = fetch(API)
    rows = fetch(API + "/exports/json")
    meta, cameras = parse_register(info, rows, datetime.now(BRISBANE).date())
    if not rows:
        meta["warning"] = "No cameras listed. Current coverage unknown."
    elif args.suburb:
        cameras = [c for c in cameras if plain(c["suburb"]) == plain(args.suburb)]
        if not cameras:
            if meta["partial"]:
                raise ValueError("Cannot verify suburb in incomplete or overdue register")
            raise InputError("Unknown suburb in council camera register")
    for street in args.street:
        cameras = [c for c in cameras if street_matches(street, c["street_name"])]
    if args.key:
        cameras = [c for c in cameras if c["key"].casefold() == args.key.casefold()]
    if args.bbox:
        west, south, east, north = args.bbox
        cameras = [c for c in cameras if west <= c["longitude"] <= east
                   and south <= c["latitude"] <= north]
    if not cameras and meta["skipped"]:
        raise ValueError("Cannot rule out matches among skipped cameras")
    meta["matched"] = len(cameras)
    if args.format == "geojson":
        return geojson_envelope([
            {"type": "Feature", "properties": c,
             "geometry": {"type": "Point", "coordinates": [c["longitude"], c["latitude"]]}}
            for c in cameras
        ], meta)
    return result_envelope(cameras, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{meta['publisher']} ({meta['licence']}) {meta['source_url']}")
    print(f"Updated {meta['latest_data']} · due {meta['update_due']} (Brisbane) · retrieved {meta['retrieved_at']}")
    print(f"{meta['matched']} matches from {meta['total']} exported records (full download)")
    if "warning" in meta:
        print(meta["warning"])
    if meta["overdue"]:
        print("Partial result — council update overdue")
    if meta["skipped"]:
        print(f"Partial result — skipped {meta['skipped_count']} records", *meta["skipped"], sep="\n")
    for c in payload["results"]:
        print(f"{c['key']}  {c['street_name']}, {c['suburb']}  "
              f"lon {c['longitude']} lat {c['latitude']} (WGS84 degrees)")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    command = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False,
                                                              help="list matching camera locations")
    command.add_argument("--suburb", type=str.strip, help="exact council suburb")
    command.add_argument("--street", type=str.strip, action="append", default=[],
                         help="street text or intersection in either order, repeat to require all")
    command.add_argument("--key", type=str.strip, help="exact council camera ID")
    command.add_argument("--json", action="store_true")
    add_spatial_arguments(command)
    machine = "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv)
    try:
        args = parser.parse_args(argv)
        if any(v is not None and not plain(v) for v in (*args.street, args.suburb, args.key)):
            raise InputError("Street, suburb and key filters must contain text")
        payload = search(args)
    except (InputError, nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        else:
            code = 6
        error = error_envelope(code, str(exc), provenance(API, PUBLISHER),
                               retry_after=getattr(exc, "retry_after", None))
        print(json.dumps(error) if machine else f"Error — {exc}", file=sys.stdout if machine else sys.stderr)
        return code
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        display(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
