#!/usr/bin/env python3
"""Read all NZ National Speed Limit Register records intersecting a WGS84 point or box."""
import argparse
import json
from urllib.parse import urlencode
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

LAYER = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/SpeedLimitZoneFull__View/FeatureServer/0"
NOTICE = ("Historical and overlapping certified records can differ from signs. "
          "Ordinary temporary limits are excluded. No determination of the applicable speed.")
DATES = ("speedLimitZoneStartDate", "speedLimitZoneEndDate", "whenEffective", "whenIneffective")
CONDITIONS = ("speedLimitZoneValue", "speedLimitZoneMinValue", "speedLimitZoneMaxValue",
              "speedLimitZoneVariableSpeed", "SeperateLaneSpeeds", "speedLimitZoneVarPrdDesc",
              "speedLimitZoneDesc", "speedLimitZoneStructureTypeName", "speedLimitZoneLanePurposeName",
              "speedLimitZoneReasonName", "speedLimitZoneSeasonalRecur", "speedLimitZoneName",
              "legalReference", "legalInstrumentTitle", "legalInstrumentURL",
              "speedManagementPlanName", "speedManagementPlanURL")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"services.arcgis.com"}, timeout=10, max_bytes=5_000_000)
    require(isinstance(data, dict) and "error" not in data, "Invalid ArcGIS response or service error")
    require(data.get("exceededTransferLimit", False) is False, "Partial ArcGIS response")
    return data


def query_params(args):
    if args.point is not None:
        try:
            x, y = map(float, args.point.split(","))
        except ValueError as exc:
            raise InvalidInput("Use --point longitude,latitude") from exc
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise InvalidInput("Point must be finite WGS84 longitude,latitude")
        coords, kind = (x, y), "esriGeometryPoint"
    else:
        if not args.bbox:
            raise InvalidInput("Provide --point or --bbox")
        west, south, east, north = args.bbox
        if east - west > 0.050000001 or north - south > 0.050000001:
            raise InvalidInput("Use a box no larger than 0.05 degrees per side")
        coords, kind = args.bbox, "esriGeometryEnvelope"
    return dict(geometry=",".join(map(str, coords)), geometryType=kind,
                inSR=4326, spatialRel="esriSpatialRelIntersects")


def instant(ms):
    require(type(ms) is int, "Expected ArcGIS milliseconds")
    # Arithmetic also works for the register's pre-1970 values on Windows.
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def record(attrs):
    for k in ("speedLimitZoneGeometryCertId", "speedLimitZoneId", "rcaZoneReferenceName",
              "speedCategoryName", "speedLimitZoneValue"):
        require(isinstance(attrs[k], str) and attrs[k].strip(), f"Missing {k}")
    require(all(k in attrs for k in CONDITIONS), "Missing conditions or legal fields")
    dates = {k: instant(attrs[k]).isoformat().replace("+00:00", "Z") if attrs[k] is not None else None
             for k in DATES}
    return {**{k: v for k, v in attrs.items() if not k.startswith("Shape__")}, "dates_utc": dates}


def check_polygon(geometry):
    require(isinstance(geometry, dict) and geometry["type"] in ("Polygon", "MultiPolygon"),
            "Missing speed zone geometry")
    coords = geometry["coordinates"]
    polygons = [coords] if geometry["type"] == "Polygon" else coords
    require(polygons, "Empty geometry")
    for polygon in polygons:
        require(polygon, "Empty polygon")
        for ring in polygon:
            require(len(ring) >= 4 and ring[0] == ring[-1], "Incomplete polygon ring")
            for x, y in ring:
                require(-180 <= x <= 180 and -90 <= y <= 90, "Invalid geographic point")


def lookup(params, geo):
    layer = fetch(LAYER + "?f=json")
    edit = instant(layer["editingInfo"]["dataLastEditDate"])
    age = datetime.now(timezone.utc) - edit
    require(timedelta(minutes=-5) <= age <= timedelta(hours=48),
            f"Stale or future register layer edit {edit.isoformat()}")
    url = LAYER + "/query?"
    ids_url = url + urlencode(dict(params, returnIdsOnly="true", f="json"))
    ids = fetch(ids_url)["objectIds"]
    require(isinstance(ids, list) and all(type(i) is int for i in ids) and len(ids) == len(set(ids)),
            "Invalid object ID list")
    if len(ids) > 100:
        raise InvalidInput("Over 100 intersections. Use a smaller box or a point.")
    source = url + urlencode(dict(params, outFields="*", outSR=4326,
                                  returnGeometry=str(geo).lower(), f="geojson" if geo else "json"))
    data = fetch(source)
    if geo:
        require(data["type"] == "FeatureCollection" and
                data["crs"]["properties"]["name"] == "EPSG:4326", "Expected WGS84 GeoJSON")
    features = data["features"]
    require(isinstance(features, list) and len(features) == len(ids), "Incomplete zone results")
    rows = [record(f["properties" if geo else "attributes"]) for f in features]
    require({r["OBJECTID"] for r in rows} == set(ids), "Zone IDs changed during request")
    info = provenance(source, "NZ Transport Agency Waka Kotahi", licence="CC BY 4.0",
                      latest_data=edit.isoformat().replace("+00:00", "Z"))
    info.update(id_source_url=ids_url, layer_url=LAYER, speed_unit="km/h", paging_complete=True,
                geometry_count=len(rows), record_count=len({r["speedLimitZoneId"] for r in rows}),
                notice=NOTICE if rows else NOTICE + " No intersection found. Limit unknown.")
    if geo:
        for r, f in zip(rows, features):
            require(f["type"] == "Feature", "Expected GeoJSON feature")
            check_polygon(f["geometry"])
            f["properties"] = r
        return geojson_envelope(features, info)
    return result_envelope(rows, info)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--point", help="WGS84 longitude,latitude")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    add_spatial_arguments(parser)
    meta = provenance(LAYER, "NZ Transport Agency Waka Kotahi", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.bbox and args.point is not None:
            raise InvalidInput("Specify only one of --point and --bbox")
        return lookup(query_params(args), args.format == "geojson")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify NSLR response: {exc}", meta)


def show(data):
    info = data["meta"]
    print(f"NZTA | {info['source_url']} | retrieved {info['retrieved_at']} | edited {info['latest_data']}")
    print(f"{info['geometry_count']} geometries, {info['record_count']} records (km/h). {info['notice']}")
    for r in data["results"]:
        print(f"\n{r['rcaZoneReferenceName']} | {r['speedCategoryName']} | {r['speedLimitZoneId']}")
        for key in CONDITIONS:
            if r[key] is not None and r[key] != "":
                print(f"  {key}: {r[key]}")
        for key, value in r["dates_utc"].items():
            print(f"  {key}: {value or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
