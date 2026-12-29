#!/usr/bin/env python3
"""Query Brisbane City Plan flood overlay polygons intersecting a point or box."""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://services2.arcgis.com/dEKgZETqwmDAh1rP/arcgis/rest/services/Flood_overlay_"
OWNER = "Brisbane City Council"
LICENCE = "CC BY 4.0"
LAYERS = {
    "river": ("Brisbane_River_flood_planning_area", "Brisbane River flood planning area"),
    "creek": ("Creek_waterway_flood_planning_area", "Creek/waterway flood planning area"),
    "overland": ("Overland_flow", "Overland flow flood planning area"),
}
MAP_REFERENCES = {"river": "OM-006.1", "creek": "OM-006.2", "overland": "OM-006.3"}
FIELDS = ("OBJECTID", "LGA_CODE", "CAT_DESC", "OVL_CAT", "OVL2_DESC", "OVL2_CAT", "DESCRIPTION")
NOTICE = ("One historical planning layer only. Boundaries may differ from parcels. Current planning controls, "
          "flood conditions, property risk and safety unknown.")


def category(layer, code):
    title = LAYERS[layer][1]
    if layer == "overland" and code == "FHA_OFP":
        return title
    if layer == "creek" and code in ("FHA_CK1", "FHA_CK2", "FHA_CK3", "FHA_CK4", "FHA_CK5"):
        return title + " " + code[-1]
    if layer == "river" and code in ("FHA_R1", "FHA_R2A", "FHA_R2B", "FHA_R3", "FHA_R4", "FHA_R5"):
        return title + " " + code[5:].lower()
    raise ValueError("unexpected flood planning category")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={"services2.arcgis.com"}, max_bytes=8_000_000, timeout=15,
    )
    if final != url:
        raise ValueError("Unexpected redirect from ArcGIS")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and data.keys() & {"next", "nextPage", "resultPaginationToken"}:
        raise ValueError("Unexpected pagination")
    return data


def fetch(url, **params):
    data = fetch_json(url + "?" + urlencode(params))
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("service error or transfer limit reached")
    return data


def spatial(args):
    if bool(args.point) == bool(args.bbox):
        raise InvalidInput("supply --point LON LAT or --bbox west,south,east,north")
    for x, y in ([args.point] if args.point else (args.bbox[:2], args.bbox[2:])):
        if not (152 <= x <= 154 and -28.5 <= y <= -26.5):
            raise InvalidInput("expected longitude then latitude near Brisbane")
    if args.bbox:
        west, south, east, north = (Decimal(str(c)) for c in args.bbox)
        if max(east - west, north - south) > Decimal("0.02"):
            raise InvalidInput("choose a smaller box, maximum 0.02 degrees per side")
    return dict(geometry=",".join(map(str, args.point or args.bbox)),
                geometryType="esriGeometryPoint" if args.point else "esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326)


def check_shape(geometry):
    coords = geometry["coordinates"]
    if geometry["type"] not in ("Polygon", "MultiPolygon") or not coords:
        raise ValueError("expected mapped polygon geometry")
    for polygon in ([coords] if geometry["type"] == "Polygon" else coords):
        if not polygon:
            raise ValueError("empty polygon")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("broken polygon ring")
            for x, y in ring:
                if not (152 <= x <= 154 and -28.5 <= y <= -26.5):
                    raise ValueError("invalid mapped coordinates")


def validate(data, ids, layer, geo, skipped=None):
    features = data["features"]
    count = data.get("count", len(ids))
    if (not isinstance(features, list) or len(features) != len(ids)
            or type(count) is not int or count != len(ids)):
        raise ValueError("unexpected polygon count")
    if geo and (data["type"] != "FeatureCollection" or data["crs"]["properties"]["name"] != "EPSG:4326"):
        raise ValueError("unexpected geometry response")
    if geo:
        # ArcGIS puts the GeoJSON transfer flag on the collection's properties.
        props = data.get("properties", {})
        if not isinstance(props, dict) or props.get("exceededTransferLimit", False) is not False:
            raise ValueError("invalid or truncated GeoJSON collection")
    expected, seen, rows = set(ids), set(), []
    for feature in features:
        row = feature.get("properties" if geo else "attributes") if isinstance(feature, dict) else None
        oid = row.get("OBJECTID") if isinstance(row, dict) else None
        if type(oid) is not int:
            continue  # Unidentified rows are accounted for by the outstanding index IDs.
        if oid not in expected or oid in seen:
            raise ValueError("duplicate or changed polygon identifier")
        if geo and "id" in feature and (type(feature["id"]) is not int or feature["id"] != oid):
            raise ValueError("conflicting GeoJSON polygon identifier")
        seen.add(oid)
        try:
            if (not isinstance(row.get("DESCRIPTION"), (str, type(None)))
                    or row["LGA_CODE"] != 1000 or row["CAT_DESC"] != "Development constraints"
                    or row["OVL_CAT"] != "DEV" or row["OVL2_DESC"] != category(layer, row["OVL2_CAT"])):
                raise ValueError("unexpected category or council")
            if geo:
                if feature["type"] != "Feature" or "id" not in feature:
                    raise ValueError("unexpected feature")
                check_shape(feature["geometry"])
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        rows.append(feature if geo else row)
    missing = sorted(expected.difference((f["properties"] if geo else f)["OBJECTID"] for f in rows))
    if missing and (not rows or skipped is None):
        raise ValueError(f"Skipped {len(missing)} unreadable polygon ID(s) {missing}")
    if missing:
        skipped.extend(missing)
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS)
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(ROOT + LAYERS["river"][0] + "/FeatureServer/0", OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        suffix, title = LAYERS[args.layer]
        url = ROOT + suffix + "/FeatureServer/0"
        meta = provenance(url, OWNER, licence=LICENCE)
        params = spatial(args)
        info = fetch(url, f="json")
        if (info["name"] != title or info["id"] != 0 or info["geometryType"] != "esriGeometryPolygon"
                or info["objectIdField"] != "OBJECTID"):
            raise ValueError("unexpected layer")
        now = datetime.now(timezone.utc)
        millis = info["editingInfo"]["dataLastEditDate"]
        if type(millis) is not int or not 1_300_000_000_000 <= millis <= now.timestamp() * 1000:
            raise ValueError("missing or future data edit date")
        edited = datetime.fromtimestamp(millis / 1000, timezone.utc)
        index = fetch(url + "/query", **params, returnIdsOnly="true", f="json")
        ids = index["objectIds"]
        if index["objectIdFieldName"] != "OBJECTID":
            raise ValueError("missing polygon ID field")
        if ids is None:
            totals = fetch(url + "/query", **params, returnCountOnly="true", f="json")
            if totals != {"count": 0} or type(totals["count"]) is not int:
                raise ValueError("Unverified polygon count")
            ids = []
        if not ids and index.keys() - {"objectIdFieldName", "objectIds", "count"}:
            raise ValueError("Unrecognised empty polygon index")
        if (not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("missing or duplicate polygon identifiers")
        if "count" in index and (type(index["count"]) is not int or index["count"] != len(ids)):
            raise ValueError("Inconsistent polygon count")
        geo = args.format == "geojson"
        if len(ids) > min(50 if geo else 2000, info["maxRecordCount"]):
            raise InvalidInput("too many polygons, choose a smaller box")
        results, skipped = [], []
        if ids:
            data = fetch(url + "/query", **params, outSR=4326, returnGeometry=str(geo).lower(),
                         outFields=",".join(FIELDS), f="geojson" if geo else "json")
            results = validate(data, ids, args.layer, geo, skipped)
        stale = (now - edited).days > 365
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=edited.isoformat())
        meta.update(layer=title, total=len(ids), returned=len(results), paging_complete=True,
                    date_kind="ArcGIS data last edited", stale=stale,
                    warning=("Layer edit over one year old. " if stale else "") + NOTICE)
        categories = Counter((item["properties"] if geo else item)["OVL2_CAT"] for item in results)
        meta.update(map_reference=MAP_REFERENCES[args.layer], category_counts=dict(categories),
                    skipped_count=len(skipped), skipped_ids=skipped)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unreadable polygon(s) with OBJECTID {skipped}."
        if not ids:
            meta["warning"] += " None listed. Coverage and flood conditions unknown."
        if geo:
            return geojson_envelope(results, meta)
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "Brisbane flood overlay request failed, coverage unknown", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify planning map: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
