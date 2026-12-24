#!/usr/bin/env python3
"""Identify Australian health regions intersecting a public WGS84 point or box."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope, geojson_envelope, parse_bbox

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Government Department of Health, Disability and Ageing"
BASE = "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/"
ITEMS = "https://www.arcgis.com/sharing/rest/content/items/"
LAYERS = {
    "mmm": ("Modified_Monash_Model_2023", "c582d51d0d604e9aba79c2b6786ef72d",
            "MMM_CODE23", "MMM_NAME23", r"[1-7]", "4.0 International"),
    "phn": ("Primary_Health_Networks", "4600e31efab349d289f967fa975db296",
            "PHN_CODE", "PHN_NAME", r"PHN[0-9]{3}", "4.0 International"),
    "gp": ("GP_Catchments_2023", "771f5408ed44494fbc09d63a67ea89e7",
           "GPC_CODE23", "GPC_NAME23", r"GP[0-9]{4}", "2.5 Australia"),
}
WARNING = ("Dated map intersections. Boundaries may have changed. Coordinate precision can affect "
           "matches near boundaries. Keep all matches. No service coverage or eligibility determination.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1000000,
                                         allowed_hosts=["services5.arcgis.com", "www.arcgis.com"])
    if final != url:
        raise ValueError("Unexpected redirect")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Expected a map response object")
    if "error" in data:
        if data["error"]["code"] in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Map access denied")
        raise nzfetch.FetchError("ArcGIS unavailable")
    return data


def footprint(args):
    if args.point is not None:
        x, y = args.point
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise Invalid("Use WGS84 longitude then latitude")
        return "esriGeometryPoint", args.point, {"type": "Point", "coordinates": args.point}
    west, south, east, north = args.bbox
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return "esriGeometryEnvelope", args.bbox, {"type": "Polygon", "coordinates": [ring]}


def query(args, layer, today):
    _, item, code, name, pattern, licence = LAYERS[args.layer]
    kind, coords, geometry = footprint(args)
    item_url = ITEMS + item + "?f=json"
    info = read(item_url)
    if (info["id"] != item or info["access"] != "public" or info["url"] + "/0" != layer
            or "Creative Commons Attribution (CC BY) " + licence not in info["licenseInfo"]):
        raise ValueError("Unexpected dataset or licence")
    month, = re.findall(r"dataset was published ([A-Za-z]+ [0-9]{4})\b", info["snippet"])
    stamp = datetime.strptime(month, "%B %Y").date()
    if stamp > today:
        raise ValueError("Future edition")
    params = dict(where="1=1", geometry=",".join(str(v) for v in coords), geometryType=kind,
                  inSR=4326, spatialRel="esriSpatialRelIntersects")
    base = layer + "/query?" + urlencode(params)
    index = read(base + "&returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != "OBJECTID" or not isinstance(ids, list)
            or len(ids) > 2000 or not all(type(i) is int for i in ids) or len(set(ids)) != len(ids)
            or index.get("exceededTransferLimit", False) is not False):
        raise ValueError("Invalid intersection index")
    page = read(base + "&outFields=%2A&returnGeometry=false&f=json")
    # ArcGIS omits field metadata for an empty intersection. Require both queries to agree.
    if (not isinstance(page, dict) or page.get("exceededTransferLimit", False) is not False
            or not isinstance(page["features"], list)):
        raise ValueError("Incomplete map page")
    if ids and not {"OBJECTID", code, name}.issubset({f["name"] for f in page["fields"]}):
        raise ValueError("Changed fields or incomplete map page")
    rows, skipped, remaining = [], [], set(ids)
    for feature in page["features"]:
        a = feature["attributes"]
        oid = a["OBJECTID"]
        if type(oid) is not int or oid not in remaining:
            raise ValueError("Unexpected or duplicate record ID")
        remaining.remove(oid)
        if (not isinstance(a.get(code), str) or not re.fullmatch(pattern, a[code])
                or not isinstance(a.get(name), str) or not a[name].strip()):
            skipped.append(f'#{oid} {a.get(name) or a.get(code) or "unnamed"}')
            continue
        rows.append(dict(code=a[code], name=a[name].strip()))
    if remaining or (ids and not rows):
        raise ValueError("Incomplete or unreadable intersections")
    attribution = "Adapted from Department of Health, Disability and Ageing, based on ABS data, CC BY " + licence
    meta = provenance(layer, OWNER, licence=attribution, latest_data=stamp.strftime("%Y-%m"))
    meta.update(layer=args.layer, source_item=item_url, total=len(ids), returned=len(rows),
                paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                warning=WARNING, query_geometry=geometry, spatial_relation="intersects", crs="WGS84")
    if not ids:
        return error_envelope(2, "No intersecting feature in this layer. Classification unknown.", meta)
    rows.sort(key=lambda r: r["code"])
    if args.format == "geojson":
        meta["geometry_note"] = "One query footprint with its matches. Region boundaries are omitted."
        feature = {"type": "Feature", "geometry": geometry, "properties": {"layer": args.layer, "matches": rows}}
        return geojson_envelope([feature], meta)
    return result_envelope(rows, meta)


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS, metavar="mmm|phn|gp")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    group.add_argument("--bbox", type=parse_bbox, metavar="west,south,east,north")
    parser.add_argument("--format", choices=("json", "geojson"))
    parser.add_argument("--json", action="store_true")
    layer = BASE
    try:
        args = parser.parse_args(argv)
        layer = BASE + LAYERS[args.layer][0] + "/FeatureServer/0"
        return query(args, layer, today or datetime.now(timezone.utc).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(layer, OWNER))
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "Map request blocked or limited" if code == 4 else "Could not read map",
                              provenance(layer, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError):
        return error_envelope(6, "Could not verify map edition, fields or intersections", provenance(layer, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print("{returned} of {total} {layer} intersections | published {latest_data} | retrieved {retrieved_at}".format(**m))
        print(m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in doc["results"]:
            print(r["code"], r["name"])
        print(m["licence"], m["source_url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
