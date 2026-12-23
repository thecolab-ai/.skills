#!/usr/bin/env python3
"""Read one radius search from the Drakes store locator."""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "drakes.com.au"
ROOT = "https://drakes.com.au"
LIMIT = 25
ZONES = {"SA": "Australia/Adelaide", "QLD": "Australia/Brisbane"}
DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
TIME = r"(?:[01]\d|2[0-3]):[0-5]\d"
SCOPE = "Includes non-retail sites. Regular local hours only. Holiday hours unknown."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def hours(markup):
    if not isinstance(markup, str):
        raise ValueError("Invalid hours field")
    result = {}
    for line in re.split(r"<br\s*/?>", markup.strip().removeprefix("<p>").removesuffix("</p>")):
        day, _, span = line.strip().partition(" ")
        if day not in DAYS or day in result:
            raise ValueError("Missing or repeated day in store schedule")
        if span not in ("Closed", "N/A - N/A") and not re.fullmatch(f"{TIME} - {TIME}", span):
            raise ValueError("Unrecognised opening time")
        result[day] = None if span == "N/A - N/A" else span
    if result.keys() != DAYS:
        raise ValueError("Incomplete weekly schedule")
    return result


def location(raw, radius):
    if not isinstance(raw, dict):
        raise ValueError("Invalid location record")
    fields = ("store", "address", "address2", "city", "state", "zip", "phone", "lat", "lng", "distance")
    if not all(isinstance(raw.get(k), str) for k in fields):
        raise ValueError("Missing or changed location field")
    state = raw["state"]
    if (state not in ZONES or not raw["store"].strip() or not re.fullmatch(r"\d{4}", raw["zip"])
            or type(raw.get("id")) is not int):
        raise ValueError("Unrecognised store, state, ID or postcode")
    lat, lon, km = (float(raw[k]) for k in ("lat", "lng", "distance"))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= km <= radius):
        raise ValueError("Invalid coordinates or distance outside search radius")
    row = {k: html.unescape(raw[k]).strip() or None for k in fields[:7]}
    row.update(id=raw["id"], latitude=lat, longitude=lon, distance_km=km,
               time_zone=ZONES[state], hours=hours(raw.get("store_opening_hours")))
    return row


def meta():
    return provenance(ROOT + "/stores/", "Drakes Supermarkets")


def search(records, radius, bbox, geo):
    if not isinstance(records, list) or len(records) > LIMIT:
        raise ValueError("Unexpected locator response")
    if not records:
        raise InvalidInput("No locations returned within this radius")
    rows = [location(item, radius) for item in records]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate location ID")
    capped = len(rows) == LIMIT
    if bbox:
        w, s, e, n = bbox
        rows = [r for r in rows if w <= r["longitude"] <= e and s <= r["latitude"] <= n]
        if not rows:
            raise InvalidInput("No returned points in box" + (" (radius search capped)" if capped else ""))
    info = {**meta(), "radius_km": radius, "source_count": len(records), "limit": LIMIT,
            "returned": len(rows), "total": None if capped else len(records), "partial": capped,
            "paging_complete": not capped, "scope": SCOPE, "data_date": None}
    if geo:
        features = [{"type": "Feature", "properties": r,
                     "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                    for r in rows]
        return geojson_envelope(features, info)
    return result_envelope(rows, info)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    near = parser.add_subparsers(required=True).add_parser("near", help="Find locations by WGS84 point", allow_abbrev=False)
    near.add_argument("latitude", type=float)
    near.add_argument("longitude", type=float)
    near.add_argument("--km", type=int, choices=(10, 25, 50), default=50)
    near.add_argument("--json", action="store_true")
    add_spatial_arguments(near)
    try:
        args = parser.parse_args(argv)
        if not (-90 <= args.latitude <= 90 and -180 <= args.longitude <= 180):
            raise InvalidInput("Invalid WGS84 latitude or longitude")
        params = urlencode({"action": "store_search", "lat": args.latitude, "lng": args.longitude,
                            "max_results": LIMIT, "search_radius": args.km})
        data = nzfetch.fetch_json(ROOT + "/wp-admin/admin-ajax.php?" + params,
                                  timeout=10, allowed_hosts={HOST}, max_bytes=1_000_000)
        return search(data, args.km, args.bbox, args.format == "geojson")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta())
    except ValueError as exc:
        return error_envelope(6, f"Locator format error: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['source_url']} • retrieved {info['retrieved_at']} • data date unknown")
        count = "partial, total unknown" if info["partial"] else "complete"
        print(f"{info['returned']} of {info['source_count']} returned locations within {info['radius_km']} km ({count})")
        print(SCOPE)
        for row in data["results"]:
            print(f"{row['store']} • {row['distance_km']} km • {row['time_zone']}")
            print(", ".join(row[k] for k in ("address", "address2", "city", "state", "zip", "phone") if row[k]))
            for day, period in row["hours"].items():
                print(f"  {day:10} {period or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
