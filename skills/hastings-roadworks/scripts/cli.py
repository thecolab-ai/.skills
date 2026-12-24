#!/usr/bin/env python3
"""Read Hastings District Council roadworks map records."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SERVICE = "https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/Roadworks_Public/FeatureServer"
OWNER = "Hastings District Council"
NOTICE = ("Includes past and future dates. Points and lines may describe the same work with "
          "different dates. Current activity and closures unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"services1.arcgis.com"}, timeout=12, max_bytes=2_000_000)
    require(isinstance(data, dict) and "error" not in data, "Invalid ArcGIS response or service error")
    require(data.get("exceededTransferLimit", False) is False, "Partial ArcGIS response")
    return data


def timestamp(ms):
    require(type(ms) is int, "Expected ArcGIS milliseconds")
    instant = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
    require(2000 <= instant.year <= 2100, "Unexpected roadworks date")
    return instant


def validate_geometry(geom, point):
    kind, coords = geom["type"], geom["coordinates"]
    require(kind == "Point" if point else kind in ("LineString", "MultiLineString"), "Unexpected geometry")
    paths = [[coords]] if point else [coords] if kind == "LineString" else coords
    require(isinstance(paths, list) and paths, "Missing geometry")
    for path in paths:
        require(isinstance(path, list) and len(path) >= (1 if point else 2), "Incomplete path")
        for lon, lat in path:
            require(175 < lon < 179 and -41 < lat < -38, "Expected WGS84 Hawke’s Bay coordinates")


def record(feature, layer):
    require(feature["type"] == "Feature", "Expected feature")
    validate_geometry(feature["geometry"], layer == 0)
    props = feature["properties"]
    require(type(props["OBJECTID"]) is int and props["STATUS"] == "Roadworks", "Unexpected feature")
    row = {"layer": layer, "object_id": props["OBJECTID"], "category": props["STATUS"]}
    for field in ("Roadname", "SectionOfRoad", "Description") if layer == 0 else ("Roadname",):
        require(isinstance(props[field], str) and props[field].strip(), f"Missing {field}")
    row.update(road=props["Roadname"].strip(), section=props.get("SectionOfRoad"),
               description=props.get("Description"))
    start, end = timestamp(props["StartDate"]), timestamp(props["EndDate"])
    require(start <= end, "Reversed work dates")
    row.update(start=start.astimezone(NZ).isoformat(), end=end.astimezone(NZ).isoformat())
    return {"type": "Feature", "properties": row, "geometry": feature["geometry"]}


def layer_records(layer, bbox):
    base = f"{SERVICE}/{layer}"
    info = fetch(base + "?f=json")
    require(info["name"] == ("Roadworks_Points" if layer == 0 else "Roadworks_Lines"), "Layer changed")
    edited = timestamp(info["editingInfo"]["dataLastEditDate"])
    now = datetime.now(timezone.utc)
    require(now - timedelta(days=120) <= edited <= now + timedelta(minutes=5),
            f"Layer {layer} stale or future edit date: {edited.isoformat()}")
    params = {"where": "STATUS='Roadworks'"}
    if bbox:
        params.update(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope",
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    query = base + "/query?"
    ids = fetch(query + urlencode(dict(params, returnIdsOnly="true", f="json")))["objectIds"]
    require(isinstance(ids, list) and all(type(i) is int for i in ids) and len(ids) == len(set(ids)),
            "Invalid object ID list")
    fields = "OBJECTID,Roadname,STATUS,StartDate,EndDate"
    if layer == 0:
        fields += ",SectionOfRoad,Description"
    source = query + urlencode(dict(params, outFields=fields, outSR=4326, f="geojson"))
    data = fetch(source)
    require(data["type"] == "FeatureCollection" and isinstance(data["features"], list), "Expected GeoJSON")
    rows = [record(f, layer) for f in data["features"]]
    require(len(rows) == len(ids) and {f["properties"]["object_id"] for f in rows} == set(ids),
            "Partial or changing map layer")
    return rows, {"layer": layer, "source_url": source, "total": len(rows),
                  "edited_utc": edited.isoformat(timespec="milliseconds")}


def lookup(args):
    rows, layers = [], []
    for layer in (0, 1):
        records, source = layer_records(layer, args.bbox)
        rows.extend(records)
        layers.append(source)
    require(rows or args.bbox, "Empty roadworks inventory")
    matches = [f for f in rows if not args.road or args.road.strip().casefold() in f["properties"]["road"].casefold()]
    if args.road and not matches:
        raise InvalidInput("No road name match in this selection. Works unknown.")
    meta = provenance(SERVICE, OWNER, latest_data=max(s["edited_utc"] for s in layers))
    meta.update(layers=layers, paging_complete=True, total=len(rows), returned=len(matches),
                time_zone="Pacific/Auckland", notice=NOTICE if matches else "No mapped intersections. Works unknown.")
    if args.format == "geojson":
        return geojson_envelope(matches, meta)
    return result_envelope([f["properties"] for f in matches], meta)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="part of mapped road name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.road is not None and not args.road.strip():
            raise InvalidInput("Supply a non-blank road filter")
        if not (args.bbox or args.road):
            raise InvalidInput("Specify a road or map box")
        return lookup(args)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(SERVICE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(SERVICE, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Hastings roadworks: {exc}", provenance(SERVICE, OWNER))


def show(data):
    m = data["meta"]
    print(f"© {OWNER} | {SERVICE} | retrieved {m['retrieved_at']}")
    for source in m["layers"]:
        print("Layer {layer} | {total} records | edited {edited_utc}".format(**source))
    print(f"{m['returned']}/{m['total']} records | Pacific/Auckland | {m['notice']}")
    for row in data["results"]:
        print("{layer}/{object_id} | {road} | {start} to {end}".format(**row))
        if row["layer"] == 0:
            print("  {section} | {description}".format(**row))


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
