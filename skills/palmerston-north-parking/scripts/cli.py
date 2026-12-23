#!/usr/bin/env python3
"""Read one Palmerston North parking map layer, optionally in a bounding box."""
import argparse
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SERVER = "https://geosite.pncc.govt.nz/arcgis/rest/services/Public/WEB_Parking/MapServer"
OWNER = "Palmerston North City Council"
LAYERS = {
    "mobility": (1, "Disabled Park"),
    "taxi": (3, "Taxi Stands"),
    "motorcycle": (4, "Motorcycle Park"),
    "loading": (6, "Loading Zone"),
    "restrictions": (8, None),
}
WARNING = ("Source date unknown. Map features may be outdated. Counts describe mapped features only. "
           "Availability, current rules and charges are unknown.")
LIMIT = 1000


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request(layer, **params):
    data = nzfetch.fetch_json(layer + "/query?" + urlencode(params), allowed_hosts={"geosite.pncc.govt.nz"},
                              timeout=12, max_bytes=4_000_000)
    if not isinstance(data, dict):
        raise ValueError("Invalid ArcGIS response")
    if "error" in data:
        code = data["error"].get("code")
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS refused access ({code})")
        raise ValueError(f"ArcGIS query failed ({code})")
    return data


def check_point(coords):
    lon, lat = coords
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (lon, lat)):
        raise ValueError("Invalid mapped position")
    if not (174 < lon < 177 and -42 < lat < -39):
        raise ValueError("Expected longitude and latitude near Palmerston North")


def parse(feature, label):
    row = feature["properties"]
    oid = row["OBJECTID"]
    if feature["type"] != "Feature" or type(oid) is not int or oid < 1 or feature["id"] != oid:
        raise ValueError("Invalid map feature identifier")
    geometry = feature["geometry"]
    coords = geometry["coordinates"]
    if label is not None:
        if geometry["type"] != "Point" or row["PARKING_TYPE"] != label:
            raise ValueError("Unexpected parking layer")
        check_point(coords)
        if (row["BAY_LOCATION"] not in ("On Street", "Off Street") or
                any(row[k] not in ("Yes", "No") for k in ("METERED", "UNDERGROUND"))):
            raise ValueError("Missing or unexpected parking attributes")
        props = dict(object_id=oid, parking_type=label, metered=row["METERED"],
                     underground=row["UNDERGROUND"], location=row["BAY_LOCATION"])
    else:
        if geometry["type"] not in ("LineString", "MultiLineString") or not coords:
            raise ValueError("Missing restriction line")
        for line in [coords] if geometry["type"] == "LineString" else coords:
            if not isinstance(line, list) or len(line) < 2:
                raise ValueError("Incomplete restriction line")
            for point in line:
                check_point(point)
        if not isinstance(row["Type"], str) or not row["Type"].strip() or "\ufffd" in row["Type"]:
            raise ValueError("Missing restriction label")
        props = dict(object_id=oid, restriction=row["Type"].strip())
    return {"type": "Feature", "properties": props, "geometry": geometry}


def crosses(start, end, box):
    """Clip the segment parameter to both closed coordinate intervals."""
    lo, hi = 0.0, 1.0
    for i, (a, b) in enumerate(zip(start, end)):
        if a == b:
            if not box[i] <= a <= box[i+2]:
                return False
            continue
        enter, leave = sorted(((box[i] - a) / (b - a), (box[i+2] - a) / (b - a)))
        lo, hi = max(lo, enter), min(hi, leave)
        if lo > hi:
            return False
    return True


def intersects(geometry, box):
    coords = geometry["coordinates"]
    if geometry["type"] == "Point":
        return box[0] <= coords[0] <= box[2] and box[1] <= coords[1] <= box[3]
    lines = [coords] if geometry["type"] == "LineString" else coords
    return any(crosses(a, b, box) for line in lines for a, b in zip(line, line[1:]))


def lookup(args):
    number, label = LAYERS[args.layer]
    layer = f"{SERVER}/{number}"
    query = {"where": "1=1"}
    count = request(layer, **query, returnCountOnly="true", f="json")["count"]
    if type(count) is not int or not 1 <= count <= LIMIT:
        raise ValueError("Empty or unexpectedly large parking layer")
    page = request(layer, **query, outFields="*", outSR=4326, orderByFields="OBJECTID",
                   resultRecordCount=LIMIT, f="geojson")
    if (page["type"] != "FeatureCollection" or page.get("exceededTransferLimit") or page.get("next")
            or page["crs"]["properties"]["name"] != "EPSG:4326"
            or not isinstance(page["features"], list) or len(page["features"]) != count):
        raise ValueError("Incomplete or changed parking map response")
    features = [parse(f, label) for f in page["features"]]
    if len({f["properties"]["object_id"] for f in features}) != count:
        raise ValueError("Repeated parking map identifier")
    if args.bbox:
        features = [f for f in features if intersects(f["geometry"], args.bbox)]
        if not features:
            raise InputError("No map entries intersect this box. " + WARNING)
    meta = provenance(layer, OWNER, licence="CC BY 4.0")
    meta.update(layer=args.layer, total=len(features), layer_total=count, paging_complete=True, bbox=args.bbox,
                warning=WARNING, coordinates="WGS84 longitude, latitude (degrees)")
    if args.format == "geojson":
        return geojson_envelope(features, meta)
    return result_envelope([dict(f["properties"], geometry=f["geometry"]) for f in features], meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a.split("=")[0] == "--format" for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(SERVER, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"{OWNER} | CC BY 4.0 | {meta['source_url']}")
        print(f"{meta['total']} features, all pages read | {meta['coordinates']} | Retrieved {meta['retrieved_at']}")
        print(WARNING)
        for row in data["results"]:
            print(" | ".join(f"{k}={v}" for k, v in row.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
