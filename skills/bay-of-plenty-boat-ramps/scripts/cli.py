#!/usr/bin/env python3
"""Canonical Python CLI for bay-of-plenty-boat-ramps."""
from __future__ import annotations

import argparse
import unicodedata
from datetime import datetime
from pathlib import Path
import json
import sys

from provenance import add_spatial_arguments, geojson_envelope, error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/BoatRamp/FeatureServer/0"
PUBLISHER = "Bay of Plenty Regional Council"
LICENCE = "Boat Ramps © Bay of Plenty Regional Council. CC BY-ND 4.0."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


FIELDS = "OBJECTID,RampType,Location,Locality,RampGrade,ConstructionMaterial,Comment"
INDEX = "/query?where=1%3D1&returnIdsOnly=true&f=json"
RAMPS = f"/query?where=1%3D1&outFields={FIELDS}&outSR=4326&orderByFields=OBJECTID&f=geojson"
NOTE = ("Records may be stale. Private and closed ramps are included. Keep RampType and Comment together. "
        "Missing values are unknown. No point confirms public access, current conditions or safety.")


def fetch(path):
    data = nzfetch.fetch_json(SOURCE_URL + path, allowed_hosts={"services1.arcgis.com"}, timeout=15)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("unavailable or truncated council layer")
    return data


def check_point(feature):
    props = feature["properties"]
    if (feature["type"] != "Feature" or type(feature["id"]) is not int
            or set(props) != set(FIELDS.split(",")) or type(props["OBJECTID"]) is not int
            or props["OBJECTID"] != feature["id"]):
        raise ValueError("changed boat ramp fields or ID")
    for key, value in props.items():
        if key != "OBJECTID" and value is not None and (
                not isinstance(value, str) or not value.strip() or "\ufffd" in value):
            raise ValueError(f"unreadable {key}")
    geom = feature["geometry"]
    x, y = geom["coordinates"]
    if geom["type"] != "Point" or not (175 < x < 179 and -40 < y < -36):
        raise ValueError("unexpected ramp coordinates")
    if any((props["Location"], props["Locality"], props["RampType"])) and not all(
            (props["Location"], props["Locality"], props["RampType"])):
        raise ValueError("incomplete ramp name or type")


def load():
    layer = fetch("?f=json")
    stamp = layer["editingInfo"]["dataLastEditDate"]
    if layer["name"] != "Boat Ramps" or type(stamp) is not int or not 946684800000 <= stamp < 4102444800000:
        raise ValueError("unrecognised layer or missing data edit time")
    edited = datetime.fromtimestamp(stamp / 1000, NZ)
    if edited > datetime.now(NZ):
        raise ValueError("future layer edit time")
    index = fetch(INDEX)
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != "OBJECTID" or not isinstance(ids, list) or not ids
            or not all(type(i) is int for i in ids) or len(ids) != len(set(ids))):
        raise ValueError("empty or invalid ramp ID list")
    page = fetch(RAMPS)
    if (page["type"] != "FeatureCollection" or page["crs"]["properties"]["name"] != "EPSG:4326"
            or not isinstance(page["features"], list) or not isinstance(page.get("properties", {}), dict)
            or page.get("properties", {}).get("exceededTransferLimit")):
        raise ValueError("incomplete or changed WGS84 feature collection")
    features = page["features"]
    for feature in features:
        check_point(feature)
    if sorted(f["id"] for f in features) != sorted(ids):
        raise ValueError("missing, duplicated or changing ramp IDs")
    if not any(f["properties"]["RampType"] for f in features):
        raise ValueError("no named ramp types in layer")
    return features, edited


def folded(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def matches(feature, place, bbox):
    props = feature["properties"]
    if place and not any(place in folded(props[k] or "") for k in ("Locality", "Location")):
        return False
    if bbox:
        west, south, east, north = bbox
        x, y = feature["geometry"]["coordinates"]
        return west <= x <= east and south <= y <= north
    return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Bay of Plenty Regional Council boat ramp map", allow_abbrev=False)
    parser.add_argument("--place")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = any(arg in {"--json", "--format", "--format=json", "--format=geojson"} for arg in argv)
    try:
        args = parser.parse_args(argv)
        place = folded((args.place or "").strip())
        if args.place is not None and not place:
            raise InputError("provide a nonblank place name")
        features, edited = load()
        rows = [f for f in features if matches(f, place, args.bbox)]
        if not rows:
            raise InputError("no matching map features. Unnamed sites cannot match a place")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=edited.isoformat())
        unnamed = sum(f["properties"]["Location"] is None for f in features)
        meta.update(total=len(features), returned=len(rows), unnamed_in_layer=unnamed, paging_complete=True,
                    latest_data_kind="layer data edit", time_zone="Pacific/Auckland",
                    coordinates="WGS84 longitude, latitude in degrees", note=NOTE)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if machine:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta), ensure_ascii=False))
    elif machine:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{len(rows)} of {len(features)} map features | {unnamed} unnamed in layer | "
              f"layer edit {meta['latest_data']} (Pacific/Auckland)")
        print(NOTE)
        for row in rows:
            print(" | ".join(f"{key}={value if value is not None else 'unknown'}"
                             for key, value in row["properties"].items())
                  + f" | WGS84 lon,lat {row['geometry']['coordinates']}")
        print(LICENCE)
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
