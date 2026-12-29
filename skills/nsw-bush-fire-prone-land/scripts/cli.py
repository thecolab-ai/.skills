#!/usr/bin/env python3
"""Query NSW bush fire prone land polygons intersecting a point or box."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/Planning_Portal_Hazard/MapServer/229"
OWNER = "NSW Rural Fire Service"
LICENCE = "Creative Commons Attribution (version unspecified)"
NAME = "Bushfire Prone Land (Non-EPI)"
NOTICE = ("Current coverage unknown. Planning map only. "
          "No current danger, safety or property certification information.")
CATEGORIES = {0: "Vegetation Buffer", 1: "Vegetation Category 1",
              2: "Vegetation Category 2", 3: "Vegetation Category 3"}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def read_json(url):
    def identity(value):
        parts = urlsplit(value)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"mapprod3.environment.nsw.gov.au"}, max_bytes=8_000_000, timeout=15,
        accept="application/json,*/*", expect_json=True)
    if identity(final) != identity(url):
        raise ValueError("Redirect changed the requested page or query")

    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return fields

    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def fetch(url, **params):
    data = read_json(url + "?" + urlencode(params))
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("service error or transfer limit reached")
    return data


def spatial(args):
    if bool(args.point) == bool(args.bbox):
        raise InvalidInput("supply --point LON LAT or --bbox west,south,east,north")
    for x, y in ([args.point] if args.point else (args.bbox[:2], args.bbox[2:])):
        if not (140 <= x <= 155 and -38 <= y <= -27):
            raise InvalidInput("expected longitude then latitude near NSW")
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
                if not (140 <= x <= 155 and -38 <= y <= -27):
                    raise ValueError("invalid mapped coordinates")


def feature_date(feature, row, today, geo):
    category = row["Category"]
    if (type(category) is not int or category not in CATEGORIES
            or row["d_Category"] != CATEGORIES[category]
            or type(row["Guideline"]) is not int or not isinstance(row["d_Guidelin"], str)):
        raise ValueError("invalid polygon attributes")
    if geo:
        if feature["type"] != "Feature" or type(feature.get("id")) is not int:
            raise ValueError("unexpected feature")
        check_shape(feature["geometry"])
    stamp = row["LastUpdate"]
    if type(stamp) is not int or stamp < 315532800000:
        raise ValueError("invalid LastUpdate timestamp")
    updated = datetime.fromtimestamp(stamp / 1000, timezone.utc).date()
    if updated > today:
        raise ValueError("future polygon date")
    return updated


def validate(data, ids, today, geo):
    features = data["features"]
    if not isinstance(features, list) or len(features) != len(ids):
        raise ValueError("unexpected polygon count")
    if geo and data["type"] != "FeatureCollection":
        raise ValueError("unexpected geometry response")
    dates, seen, results = {}, set(), []
    key = "properties" if geo else "attributes"
    for feature in features:
        row = feature.get(key) if isinstance(feature, dict) else None
        oid = row.get("OBJECTID") if isinstance(row, dict) else None
        # Both GeoJSON identifiers must agree, even on a damaged feature.
        fid = feature.get("id") if geo and isinstance(feature, dict) else None
        claimed = {value for value in (oid, fid) if type(value) is int}
        if len(claimed) > 1 or claimed.intersection(seen) or not claimed.issubset(ids):
            raise ValueError("polygon identifiers changed")
        seen.update(claimed)
        if type(oid) is not int:
            continue
        try:
            updated = feature_date(feature, row, today, geo)
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError):
            continue
        dates[oid] = updated
        row["updated_utc"] = updated.isoformat()
        row["stale"] = (today - updated).days > 365
        results.append(feature if geo else row)
    if not results:
        raise ValueError("no verifiable mapped polygons")
    skipped = [f"OBJECTID {oid}" for oid in ids if oid not in dates]
    return results, max(dates.values()), skipped


def legend(info):
    """Use only colours explicitly keyed to the layer's category labels."""
    drawing = info.get("drawingInfo")
    renderer = drawing.get("renderer") if isinstance(drawing, dict) else None
    if not isinstance(renderer, dict) or renderer.get("field1") != "Category":
        return {}
    items = renderer.get("uniqueValueInfos")
    if not isinstance(items, list):
        return {}
    labels = {str(code): name for code, name in CATEGORIES.items()}
    colours = {}
    conflicts = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("symbol"), dict):
            continue
        label = labels.get(str(item.get("value")))
        colour = item["symbol"].get("color")
        if (label and item.get("label") == label and isinstance(colour, list) and len(colour) == 4
                and all(type(v) is int and 0 <= v <= 255 for v in colour)):
            if label in colours and colours[label] != colour:
                conflicts.add(label)
            colours[label] = colour
    return {label: colour for label, colour in colours.items() if label not in conflicts}


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        params = spatial(args)
        info = fetch(URL, f="json")
        if info["name"] != NAME or info["id"] != 229 or info["geometryType"] != "esriGeometryPolygon":
            raise ValueError("unexpected layer")
        index = fetch(URL + "/query", **params, returnIdsOnly="true", f="json")
        ids = index["objectIds"]
        if index["objectIdFieldName"] != "OBJECTID":
            raise ValueError("missing polygon ID field")
        geo = args.format == "geojson"
        if ids is None and set(index) == {"objectIdFieldName", "objectIds"}:
            meta.update(layer=NAME, total=0, returned=0, paging_complete=True, stale=None,
                        warning="No mapped intersection. Coverage and category unknown. " + NOTICE)
            return geojson_envelope([], meta) if geo else result_envelope([], meta)
        if (not ids or not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("missing or duplicate polygon identifiers")
        if len(ids) > min(50, info["maxRecordCount"]):
            raise InvalidInput("too many polygons, choose a smaller box")
        data = fetch(URL + "/query", **params, outSR=4326, returnGeometry=str(geo).lower(),
                     outFields="OBJECTID,Category,d_Category,Guideline,d_Guidelin,LastUpdate",
                     f="geojson" if geo else "json")
        results, updated, skipped = validate(data, ids, datetime.now(timezone.utc).date(), geo)
        stale = any((r["properties"] if geo else r)["stale"] for r in results)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(layer=NAME, total=len(ids), returned=len(results), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, legend_rgba=legend(info),
                    stale=stale, warning=("Some updates exceed one year. " if stale else "") + NOTICE)
        if skipped:
            meta["warning"] = "Partial map. Dates and categories cover verified polygons only. " + meta["warning"]
        if geo:
            return geojson_envelope(results, meta)
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "NSW planning map request failed, coverage unknown", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify bush fire map: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
