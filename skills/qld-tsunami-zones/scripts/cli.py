#!/usr/bin/env python3
"""Read Queensland tsunami evacuation map zones intersecting a WGS84 point or small box."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://services1.arcgis.com/vkTwD8kHw2woKBqV/arcgis/rest/services/Tsunami_LGA_AEIP_Data_V2/FeatureServer/0"
MAP = "https://www.arcgis.com/sharing/rest/content/items/32c1f9d2f16b471c86666a17b37b81c8/data"
OWNER = "Queensland Fire Department"
CREDIT = "State of Queensland (Queensland Fire Department). Third-party rights may apply. Selected attributes."
FIELDS = ("OBJECTID_1", "LGA_Name", "Evac_zone", "Source", "Data_Supplied")
NOTE = ("Planning map only. Broad estimates may be outdated. Not a warning or evacuation instruction. "
        "No match does not establish safety. Coverage and current conditions are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--point", nargs=2, type=float, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if bool(args.point) == bool(args.bbox):
        raise InputError("Supply exactly one of --point LON LAT or --bbox W,S,E,N")
    if args.point:
        lon, lat = args.point
        if not 137 <= lon <= 154 or not -29 <= lat <= -9:
            raise InputError("Outside the coastal Queensland search window")
    else:
        w, s, e, n = args.bbox
        if not (137 <= w < e <= 154 and -29 <= s < n <= -9) or max(e - w, n - s) > 0.100000001:
            raise InputError("Use a coastal Queensland box up to 0.1 degrees per axis")
    return args


def request(path, f="json", **params):
    url = path + "?" + urlencode(dict(f=f, **params))
    data = nzfetch.fetch_json(url, timeout=16, max_bytes=12000000,
                              allowed_hosts={"services1.arcgis.com", "www.arcgis.com"})
    if not isinstance(data, dict):
        raise ValueError("Invalid map response")
    if "error" in data:
        code = data["error"]["code"]
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and code >= 500:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS error ({code})")
    if data.get("exceededTransferLimit", False) is not False:
        raise ValueError("Incomplete map response. Reduce the query area.")
    return data


def layer_date():
    layers = request(MAP)["operationalLayers"]
    layer, = [r for r in layers if r["url"] == SOURCE]
    if (layer["visibility"] is not True or layer["itemId"] != "c8cefa865c7849dabe1cd775e78523ae"
            or layer.get("layerDefinition", {}).get("definitionExpression")):
        raise ValueError("Planning map layer changed")
    info = request(SOURCE)
    if (info["name"] != "Tsunami_LGA_AEIP_Data" or info["objectIdField"] != FIELDS[0]
            or info["geometryType"] != "esriGeometryPolygon"
            or not set(FIELDS) <= {field["name"] for field in info["fields"]}):
        raise ValueError("Layer or fields changed")
    stamp = info["editingInfo"]["dataLastEditDate"]
    if type(stamp) is not int:
        raise ValueError("Missing data edit date")
    modified = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    if not datetime(2021, 5, 1, tzinfo=timezone.utc) <= modified <= datetime.now(timezone.utc):
        raise ValueError("Unexpected layer data edit date")
    return modified


def check_geometry(geometry):
    kind, coords = geometry["type"], geometry["coordinates"]
    if kind not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        raise ValueError("Missing zone polygon")
    for polygon in ([coords] if kind == "Polygon" else coords):
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("Missing polygon rings")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("Incomplete polygon ring")
            for lon, lat in ring:
                if (type(lon) not in (int, float) or type(lat) not in (int, float)
                        or not 137 <= lon <= 154 or not -29 <= lat <= -9):
                    raise ValueError("Invalid WGS84 position")


def zone(feature, modified, spatial):
    row = {field: feature["properties"][field] for field in FIELDS}
    if (feature["type"] != "Feature" or type(row["OBJECTID_1"]) is not int
            or feature["id"] != row["OBJECTID_1"]):
        raise ValueError("Zone identifier mismatch")
    for field in FIELDS[1:]:
        if not isinstance(row[field], str) or not row[field].strip():
            raise ValueError(f"Missing {field}")
    if not row["Evac_zone"].startswith("Tsunami Evacuation Zone - "):
        raise ValueError("Unexpected zone label")
    supplied = datetime.strptime(row["Data_Supplied"], "%B %Y").replace(tzinfo=timezone.utc)
    if supplied > modified + timedelta(hours=10):
        raise ValueError("Supply date after data edit")
    if spatial:
        check_geometry(feature["geometry"])
        return dict(type="Feature", id=feature["id"], geometry=feature["geometry"], properties=row)
    return row


def search(args):
    modified = layer_date()
    params = dict(where="1=1", geometry=",".join(map(str, args.point or args.bbox)), inSR=4326,
                  geometryType="esriGeometryPoint" if args.point else "esriGeometryEnvelope",
                  spatialRel="esriSpatialRelIntersects")
    path = SOURCE + "/query"
    matches = request(path, **params, returnIdsOnly="true")
    ids = matches["objectIds"]
    if (matches["objectIdFieldName"] != FIELDS[0] or not isinstance(ids, list)
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Invalid zone identifier list")
    spatial = args.format == "geojson"
    data = request(path, **params, f="geojson", outSR=4326, returnGeometry=str(spatial).lower(),
                   outFields=",".join(FIELDS))
    features = data["features"]
    if (data["type"] != "FeatureCollection" or data["crs"]["properties"]["name"] != "EPSG:4326"
            or not isinstance(features, list) or len(features) != len(ids)
            or {f["id"] for f in features} != set(ids)):
        raise ValueError("Incomplete or changing set of zone polygons")
    rows, skipped = [], []
    for feature in features:
        try:
            rows.append(zone(feature, modified, spatial))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(id=feature["id"], reason=str(exc)))
    meta = provenance(SOURCE, OWNER, licence=CREDIT, latest_data=modified.isoformat())
    meta.update(total=len(ids), returned=len(rows), paging_complete=True, warning=NOTE,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                point=args.point, bbox=args.bbox, latest_data_field="layer dataLastEditDate")
    if not ids:
        meta["message"] = "No matching polygon in this planning layer. Safety unknown."
    elif not rows:
        return error_envelope(6, "No verified zones. " + skipped[0]["reason"], meta)
    return (geojson_envelope if spatial else result_envelope)(rows, meta)


def query(argv):
    try:
        return search(arguments(argv))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify Queensland map records: {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, "|", meta["returned"], "of", meta["total"], "mapped zones")
        print(NOTE)
        if "message" in meta:
            print(meta["message"])
        if meta["partial"]:
            print("Partial results, skipped", meta["skipped"])
        for row in data["results"]:
            print("{Evac_zone} | {LGA_Name} | {Source} | {Data_Supplied} | {OBJECTID_1}".format(**row))
        print("Layer data edit", meta["latest_data"], "| retrieved", meta["retrieved_at"])
        print(SOURCE, CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
