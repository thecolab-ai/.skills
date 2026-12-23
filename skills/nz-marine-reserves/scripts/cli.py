#!/usr/bin/env python3
"""Read the Department of Conservation's mapped NZ marine reserve records."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

LAYER = "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_Marine_Reserves_FHV/FeatureServer/0"
ITEM = "8c8b619c000f449dadb69d2103424bd1"
OWNER = "Department of Conservation"
FIELDS = "OBJECTID,NaPALIS_ID,Name,Start_Date,End_Date,Recorded_Area,Legislation,Section"
ACTS = {"S3_MARINE_RESERVE": "MARINE_RESERVES_ACT",
        "S13_MARINE_RESERVES_DECLARED": "HAURAKI_GULF_TIKAPA_MOANA_MARINE_PROTECTION_ACT_2025"}
WARNING = ("DOC map data may be out of date. Marine reserves only. This lookup cannot establish "
           "legal boundaries or permission to fish, dive or collect.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fold(text):
    plain = unicodedata.normalize("NFD", text.casefold())
    return re.findall("[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c)))


def request(path="", **params):
    params.setdefault("f", "json")
    payload = nzfetch.fetch_json(LAYER + path + "?" + urlencode(params),
                                 timeout=15, allowed_hosts=("services1.arcgis.com",))
    if not isinstance(payload, dict):
        raise ValueError("unexpected ArcGIS response")
    if "error" in payload:
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        raise ValueError(f"ArcGIS rejected the query ({code})")
    return payload


def timestamp(ms):
    if type(ms) is not int:
        raise ValueError("missing or invalid ArcGIS date")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def layer_date(layer, now):
    if layer["serviceItemId"] != ITEM or layer["geometryType"] != "esriGeometryPolygon":
        raise ValueError("unexpected DOC layer")
    if [field["alias"] for field in layer["fields"] if field["name"] == "Recorded_Area"] != ["Recorded Area (ha)"]:
        raise ValueError("DOC recorded area field or unit changed")
    edited = timestamp(layer["editingInfo"]["dataLastEditDate"])
    if not timedelta(0) <= now - edited <= timedelta(days=30):
        raise ValueError(f"stale or future DOC layer edit time {edited.isoformat()}")
    return edited.isoformat().replace("+00:00", "Z")


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def record(row):
    name, area = row["Name"], row["Recorded_Area"]
    if not isinstance(name, str) or not name.strip() or not all(
            type(row[k]) is int and row[k] > 0 for k in ("OBJECTID", "NaPALIS_ID")):
        raise ValueError("missing reserve name or identifier")
    if row["Section"] not in ACTS or ACTS[row["Section"]] != row["Legislation"]:
        raise ValueError("unexpected marine reserve legislation or section")
    if area is not None and (not number(area) or area <= 0):
        raise ValueError("invalid recorded hectares")
    start = timestamp(row["Start_Date"])
    end = timestamp(row["End_Date"]) if row["End_Date"] is not None else None
    if end and end < start:
        raise ValueError("invalid reserve date range")
    return {"name": name, "napalis_id": row["NaPALIS_ID"], "recorded_area_ha": area,
            "start_date": start.astimezone(NZ).date().isoformat(),
            "end_date": end.astimezone(NZ).date().isoformat() if end else None,
            "legislation": row["Legislation"], "section": row["Section"]}


def selection(args):
    if args.point is not None:
        lon, lat = args.point
        if args.bbox or not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise InvalidInput("use one WGS84 --point LON LAT or --bbox")
        geometry, kind = args.point, "esriGeometryPoint"
    elif args.bbox:
        geometry, kind = args.bbox, "esriGeometryEnvelope"
    else:
        return {}
    return {"inSR": 4326, "geometry": ",".join(map(str, geometry)), "geometryType": kind,
            "spatialRel": "esriSpatialRelIntersects"}


def reserves(spatial):
    query = {"where": "1=1", **spatial}
    count = request("/query", returnCountOnly="true", **query)["count"]
    if type(count) is not int or not 0 <= count <= 1000 or (not spatial and not count):
        raise ValueError("unexpected DOC marine reserve count")
    if not count:
        raise InvalidInput("no mapped marine reserve intersects this selection. " + WARNING)
    rows = {}
    seen = set()
    for _ in range(10):
        page = request("/query", outFields=FIELDS, returnGeometry="false", orderByFields="OBJECTID ASC",
                       resultOffset=len(rows), resultRecordCount=100, **query)
        if not isinstance(page["features"], list) or not page["features"]:
            raise ValueError("missing DOC records")
        for feature in page["features"]:
            attrs = feature["attributes"]
            entry = record(attrs)
            if attrs["OBJECTID"] in rows or entry["napalis_id"] in seen:
                raise ValueError("duplicate DOC record")
            rows[attrs["OBJECTID"]] = entry
            seen.add(entry["napalis_id"])
        if page.get("exceededTransferLimit", False) is False:
            if len(rows) == count:
                return rows
            break
        if len(rows) >= count:
            break
    raise ValueError(f"incomplete or inconsistent DOC pages ({len(rows)} rows, count {count})")


def validate_geometry(geometry):
    kind, coords = geometry["type"], geometry["coordinates"]
    if kind not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        raise ValueError("expected marine reserve polygons")
    for polygon in [coords] if kind == "Polygon" else coords:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("empty marine reserve polygon")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("incomplete boundary ring")
            for lon, lat in ring:
                if not number(lon) or not number(lat) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise ValueError("invalid WGS84 boundary")


def boundaries(rows):
    features = []
    ids = list(rows)
    for offset in range(0, len(ids), 10):
        batch = ids[offset:offset+10]
        reply = request("/query", objectIds=",".join(map(str, batch)), outFields="OBJECTID,NaPALIS_ID",
                        returnGeometry="true", outSR=4326, f="geojson")
        if (reply["type"] != "FeatureCollection" or reply.get("exceededTransferLimit")
                or reply.get("crs", {}).get("properties", {}).get("name", "EPSG:4326") != "EPSG:4326"):
            raise ValueError("unexpected or incomplete WGS84 response")
        pending = set(batch)
        for feature in reply["features"]:
            props = feature["properties"]
            key = props["OBJECTID"]
            if feature["type"] != "Feature" or key not in pending or rows[key]["napalis_id"] != props["NaPALIS_ID"]:
                raise ValueError("reserve IDs changed during boundary retrieval")
            pending.remove(key)
            validate_geometry(feature["geometry"])
            features.append({"type": "Feature", "properties": rows[key], "geometry": feature["geometry"]})
        if pending:
            raise ValueError("missing DOC boundaries")
    return features


def lookup(args):
    spatial = selection(args)
    words = fold(args.name) if args.name is not None else []
    if args.name is not None and not words:
        raise InvalidInput("supply words in the DOC reserve name")
    edited = layer_date(request(), datetime.now(timezone.utc))
    rows = reserves(spatial)
    matches = {k: v for k, v in rows.items() if set(words) <= set(fold(v["name"]))}
    if not matches:
        raise InvalidInput("no DOC reserve name matches in the selection. " + WARNING)
    features = boundaries(matches) if args.format == "geojson" else None
    meta = provenance(LAYER, OWNER, licence="CC BY 4.0", latest_data=edited)
    meta.update(total=len(matches), before_name_filter=len(rows), complete=True,
                attribution=f"Crown Copyright: Department of Conservation Te Papa Atawhai {edited[:4]}",
                warning=WARNING, missing_area_count=sum(r["recorded_area_ha"] is None for r in matches.values()))
    if features is not None:
        return geojson_envelope(features, meta)
    return result_envelope(sorted(matches.values(), key=lambda r: r["name"]), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"), help="WGS84 point intersection")
    parser.add_argument("--name", help="match words in DOC's name, ignoring macrons")
    parser.add_argument("--json", action="store_true", help="print records and provenance as JSON")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv)
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.UnexpectedReply:
        code, message = 6, "invalid ArcGIS JSON"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"DOC map data error: {exc}"
    else:
        if machine:
            print(json.dumps(data, ensure_ascii=False))
        else:
            meta = data["meta"]
            print(f"{meta['total']} matching records, all pages read")
            for row in data["results"]:
                area = row["recorded_area_ha"]
                print(f"{row['name']} (NaPALIS {row['napalis_id']}) | {str(area)+' ha' if area else 'area unknown'}")
                print(f"  Start {row['start_date']} | End {row['end_date'] or 'unspecified'} | {row['legislation']} / {row['section']}")
            print(f"{meta['attribution']} (CC BY 4.0)\n{LAYER}\nEdited {meta['latest_data']} | Retrieved {meta['retrieved_at']}\n{WARNING}")
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(LAYER, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
