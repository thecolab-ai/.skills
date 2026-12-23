#!/usr/bin/env python3
"""Intersect WGS84 coordinates with Australia's March 2025 federal electoral divisions."""
import argparse
import json
import math
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services-ap1.arcgis.com"
LAYER = (f"https://{HOST}/ypkPEy1AmwPKGNNv/arcgis/rest/services/"
         "Federal_Electoral_Boundaries_2025/FeatureServer/0")
ITEM = "6b76debb96fa456a8d237a09de680e9e"
EDITION = "Federal Electoral Divisions (March 2025)"
OWNER = "Australian Electoral Commission via Digital Atlas of Australia"
TERMS = "© Commonwealth of Australia (Australian Electoral Commission) 2025, CC BY 4.0"
SCOPE = ("March 2025 boundaries only. Later redistributions are excluded. "
         "A map intersection does not establish enrolment.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url, **params):
    data = nzfetch.fetch_json(url + "?" + urlencode(params), allowed_hosts={HOST},
                              timeout=20, max_bytes=8_000_000)
    if not isinstance(data, dict):
        raise ValueError("Unexpected Digital Atlas response")
    if "error" in data:
        error = data["error"]
        code = error.get("code") if isinstance(error, dict) else None
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"Digital Atlas rejected query ({code})")
        raise nzfetch.FetchError(f"Digital Atlas query failed ({code})")
    if data.get("exceededTransferLimit"):
        raise ValueError("Partial Digital Atlas response. Try a smaller area.")
    return data


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def valid_point(pair):
    return (isinstance(pair, list) and len(pair) == 2 and all(number(x) for x in pair)
            and -180 <= pair[0] <= 180 and -90 <= pair[1] <= 90)


def check_shape(geometry):
    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise ValueError("Missing or unexpected division geometry")
    polygons = geometry.get("coordinates")
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    if not isinstance(polygons, list) or not polygons:
        raise ValueError("Missing polygon coordinates")
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("Missing polygon rings")
        for ring in polygon:
            if (not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]
                    or not all(valid_point(pair) for pair in ring)):
                raise ValueError("Unclosed ring or invalid WGS84 coordinates")


def divisions(args, meta):
    if args.point is not None and not valid_point(args.point):
        raise InputError("Use finite WGS84 longitude (-180 to 180) and latitude (-90 to 90)")
    layer = fetch(LAYER, f="json")
    if (layer.get("name") != EDITION or layer.get("serviceItemId") != ITEM
            or layer.get("geometryType") != "esriGeometryPolygon" or layer.get("id") != 0):
        raise ValueError("Expected the March 2025 federal boundary edition")
    geo = args.format == "geojson"
    params = dict(where="1=1", geometry=",".join(map(str, args.point or args.bbox)),
                  geometryType="esriGeometryPoint" if args.point else "esriGeometryEnvelope",
                  inSR=4326, spatialRel="esriSpatialRelIntersects")
    count = fetch(LAYER + "/query", **params, f="json", returnCountOnly="true").get("count")
    if type(count) is not int or not 0 <= count <= 150:
        raise ValueError("Missing or unexpected division count")
    if count == 0:
        raise InputError("No March 2025 federal division intersects this location. Check longitude and latitude.")
    if geo and count > 3:
        raise InputError("Full polygons can be large. Narrow the area to at most three divisions for GeoJSON.")
    data = fetch(LAYER + "/query", **params, outFields="objectid,elect_div,area_sqkm",
                 returnGeometry="true" if geo else "false", outSR=4326, f="geojson" if geo else "json")
    if geo and (data.get("type") != "FeatureCollection" or
                data.get("crs") != {"type": "name", "properties": {"name": "EPSG:4326"}}):
        raise ValueError("Expected WGS84 GeoJSON")
    features = data.get("features")
    if not isinstance(features, list) or len(features) != count:
        raise ValueError("Division count disagrees with returned features")
    results, names, ids = [], set(), set()
    for feature in features:
        if not isinstance(feature, dict):
            raise ValueError("Malformed division record")
        fields = feature.get("properties" if geo else "attributes")
        if not isinstance(fields, dict):
            raise ValueError("Missing division attributes")
        name, area, oid = (fields.get(k) for k in ("elect_div", "area_sqkm", "objectid"))
        if (not isinstance(name, str) or not name.strip() or "\ufffd" in name or name in names
                or type(oid) is not int or oid in ids or not number(area) or area <= 0):
            raise ValueError("Invalid or repeated division, ID or area")
        names.add(name)
        ids.add(oid)
        row = dict(division=name, area_sqkm=area)
        if geo:
            if feature.get("type") != "Feature":
                raise ValueError("Malformed GeoJSON feature")
            check_shape(feature.get("geometry"))
            row = dict(type="Feature", properties=row, geometry=feature["geometry"])
        results.append(row)
    meta.update(total=count, paging_complete=True, scope=SCOPE, edition=EDITION,
                operation="point intersection" if args.point else "bounding box intersection")
    if args.point and count > 1:
        meta["warnings"] = ["Multiple divisions intersect the point. Keep all matches."]
    return geojson_envelope(results, meta) if geo else result_envelope(results, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    command = parser.add_subparsers(required=True).add_parser("find", allow_abbrev=False)
    place = command.add_mutually_exclusive_group(required=True)
    place.add_argument("--point", nargs=2, type=float, metavar=("LON", "LAT"))
    place.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    command.add_argument("--format", choices=("json", "geojson"), default="json")
    command.add_argument("--json", action="store_true")
    meta = provenance(LAYER, OWNER, licence=TERMS, latest_data="2025-03")
    try:
        args = parser.parse_args(argv)
        return divisions(args, meta)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = run(argv)
    if "--json" in argv or "--format" in argv or any(arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['total']} matching divisions. {SCOPE}")
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['division']} | {row['area_sqkm']} km²")
        print(f"{TERMS} | {LAYER} | retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
