#!/usr/bin/env python3
"""Look up designated Brisbane park sites in the council asset dataset."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import sys

from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import add_spatial_arguments, geojson_envelope, error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/park-designated-sites-for-bookings"
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council, CC BY 4.0 with exceptions"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


FLAGS = ("active_site", "drinking_fountain_within_50m", "tap_within_50m", "toilets_within_100m",
         "accessible_toilet", "wheelchair_accessible", "vehicle_access", "parking_available",
         "accessible_parking", "marquee_permitted", "jumping_castle_permitted", "petting_zoo_permitted")
DETAILS = ("power_type_available", "shade_cover_type", "shade_coverage", "primary_surface_material")
COLUMNS = ("sap_equipment", "item_description", "item_type", "park_name", "suburb", "site_capacity",
           *FLAGS, *DETAILS, "geo_point_2d")
EXPORT = SOURCE_URL + "/exports/json?select=" + ",".join(COLUMNS) + "&limit=-1"
PARK_PAGE = ("https://www.brisbane.qld.gov.au/parks-and-recreation/parks-and-greenspaces/"
             "find-park-facilities-and-locations/kangaroo-point-parks")
SCOPE = ("Council dataset only. Site lists and capacities can differ from park pages. "
         "Kangaroo Point Open Air Amphitheatre capacity differed between sources on 23 December 2026 UTC. Active and permission flags "
         "do not establish availability, approval, safe capacity or current access. Confirm with Council.")


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("unverified site text")
    return " ".join(value.split())


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=14, max_bytes=2000000)


def record(item):
    key = item["sap_equipment"]
    if type(key) is not int or key < 1 or item["item_type"] != "BOOKING SITE":
        raise ValueError("unverified site identity")
    row = dict(site_id=key, park=text(item["park_name"]), site=text(item["item_description"]),
               suburb=text(item["suburb"]))
    for field in FLAGS:
        value = item.get(field)
        row[field] = value if value in ("YES", "NO") else None
    for field in DETAILS:
        try:
            row[field] = text(item.get(field))
        except ValueError:
            row[field] = None
    capacity = item.get("site_capacity")
    row["dataset_capacity_people"] = capacity if type(capacity) is int and capacity > 0 else None
    point = item.get("geo_point_2d")
    coords = None
    if isinstance(point, dict):
        x, y = point.get("lon"), point.get("lat")
        if type(x) in (float, int) and type(y) in (float, int) and 152 < x < 154 and -28 < y < -27:
            coords = [x, y]
    row["coordinates"] = coords
    row["unknown"] = [k for k, v in row.items() if v is None]
    return row


def stamp(value):
    when = datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    if not when.tzinfo or when > datetime.now(timezone.utc):
        raise ValueError("unknown or future council timestamp")
    return when


def parse(dataset, items, args):
    details = dataset["metas"]["default"]
    if (dataset["dataset_id"] != SOURCE_URL.rsplit("/", 1)[1] or details["publisher"] != PUBLISHER
            or details["license"] != "CC BY 4.0"):
        raise ValueError("unexpected publisher, dataset or licence")
    processed = stamp(details["data_processed"])
    modified = stamp(details["modified"])
    if not isinstance(items, list) or not items or str(len(items)) != str(details["records_count"]):
        raise ValueError("empty or incomplete park site export")
    if not set(COLUMNS) <= {k for r in items if isinstance(r, dict) for k in r}:
        raise ValueError("missing park site columns")
    counts = Counter(r["sap_equipment"] for r in items
                     if isinstance(r, dict) and type(r.get("sap_equipment")) is int)
    results, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            row = record(item)
        except (ValueError, KeyError, TypeError) as exc:
            ident = item.get("sap_equipment") if isinstance(item, dict) else None
            skipped.append(dict(row=pos, site_id=ident if type(ident) is int else None, reason=str(exc)))
            continue
        if counts[row["site_id"]] > 1:
            skipped.append(dict(row=pos, site_id=row["site_id"], reason="duplicate equipment ID"))
            continue
        if args.suburb and args.suburb.casefold() != row["suburb"].casefold():
            continue
        if args.name and not any(args.name.casefold() in row[k].casefold() for k in ("site", "park")):
            continue
        if args.bbox:
            if not row["coordinates"]:
                skipped.append(dict(row=pos, site_id=row["site_id"], reason="unknown map point"))
                continue
            x, y = row["coordinates"]
            west, south, east, north = args.bbox
            if not (west <= x <= east and south <= y <= north):
                continue
        results.append(row)
    scope = SCOPE
    if (datetime.now(timezone.utc) - processed).days > 180:
        scope += " Dataset processed over 180 days ago. Conditions may have changed."
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=processed.isoformat())
    meta.update(export_url=EXPORT, dataset_modified=modified.isoformat(), scope=scope,
                comparison_page=PARK_PAGE, timezone="Australia/Brisbane", total=len(items),
                returned=len(results), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                partial=bool(skipped or any(r["unknown"] for r in results)))
    if not results:
        if skipped:
            return error_envelope(6, "No confirmed match in partial dataset", meta)
        return error_envelope(2, "No listed site matches these filters", meta)
    if args.format == "geojson":
        return geojson_envelope([
            dict(type="Feature", properties=r,
                 geometry=dict(type="Point", coordinates=r["coordinates"]) if r["coordinates"] else None)
            for r in results], meta)
    return result_envelope(results, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="exact suburb")
    parser.add_argument("--name", help="part of a park or site name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        for key in ("name", "suburb"):
            value = getattr(args, key)
            if value is not None:
                if not value.strip():
                    raise InputError("provide a nonblank site name or suburb")
                setattr(args, key, text(value))
        dataset = fetch(url)
        url = EXPORT
        return parse(dataset, fetch(url), args)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify site data: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], m.get("skipped", []), file=sys.stderr)
    else:
        print(LICENCE, SOURCE_URL)
        print(m["returned"], "of", m["total"], "sites. Processed", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["scope"], m["comparison_page"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in result["results"]:
            print(r["site_id"], r["site"], r["park"], r["suburb"], sep=" | ")
            for key in ("dataset_capacity_people", *FLAGS, *DETAILS, "coordinates"):
                print(" ", key.replace("_", " "), r[key] if r[key] is not None else "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
