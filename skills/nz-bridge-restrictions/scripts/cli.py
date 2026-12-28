#!/usr/bin/env python3
"""Read one NZTA heavy-vehicle bridge restriction layer by text or map box."""
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
import re
from pathlib import Path
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/"
MAX = ROOT + "50Max_RoadRestrictions/FeatureServer/"
HPMV = ROOT + "Bridges_Not_Permitted_To_Cross/FeatureServer/0"
LAYERS = {
    "50max-state": (MAX + "2", "Freight SH Restrictions 50MAX", "OBJECTID_1",
                    ("name", "structureN", "stateHighw", "BSN", "networkA1")),
    "50max-local": (MAX + "3", "Freight RCA Bridge Restrictions 50MAX", "OBJECTID_1",
                    ("name", "RCA", "roadName", "maxHPMV", "status", "removed")),
    "hpmv-local": (HPMV, "Bridges Not Permitted To Cross", "OBJECTID",
                   ("bridgeName", "roadControllingAuthority", "island")),
}
PAGE = 1000
NOTICE = ("Only listed points in the selected bridge layer. No road network, permit coverage, route or "
          "live closures. Neither a match nor an omission determines whether a vehicle may cross. "
          "Status and maxHPMV are source labels, not clearance. Blank fields are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    obj = nzfetch.fetch_json(url, allowed_hosts={"services.arcgis.com"}, timeout=12, max_bytes=2_000_000, same_page=True)
    error = obj.get("error") if isinstance(obj, dict) else None
    if isinstance(error, dict) and error.get("code") in (401, 403, 429, 498, 499):
        raise nzfetch.Blocked(f"ArcGIS refused request (code {error['code']})")
    empty_page.no_error(obj, ignore=("exceededTransferLimit",))  # checked below, page by page
    if not isinstance(obj, dict) or "error" in obj or obj.get("exceededTransferLimit"):
        raise ValueError("ArcGIS error or incomplete response")
    return obj


def point(feature, oid, fields, expected):
    props, geometry = feature["properties"], feature["geometry"]
    if feature["type"] != "Feature" or geometry["type"] != "Point":
        raise ValueError("Wrong point type")
    x, y = geometry["coordinates"]
    if not 165 <= x <= 180 or not -48 <= y <= -33:
        raise ValueError("Invalid NZ bridge coordinates")
    values = {oid: expected}
    for key in fields:
        val = props[key]
        if val is not None and not isinstance(val, str):
            raise ValueError(f"Changed bridge field {key}")
        values[key] = (val.strip() or None) if val else None
    if not values[fields[0]] or values.get("removed") is not None:
        raise ValueError("Missing bridge name or unexpected removal flag")
    return dict(type="Feature", id=expected, properties=values, geometry=geometry)


def load(layer):
    url, title, oid, fields = LAYERS[layer]
    details = fetch(url + "?f=json")
    if (details["name"] != title or details["objectIdField"] != oid
            or details["geometryType"] != "esriGeometryPoint"):
        raise ValueError("Unexpected bridge layer")
    stamp = details["editingInfo"]["dataLastEditDate"]
    if type(stamp) is not int:
        raise ValueError("Missing data edit date")
    edited = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    age = datetime.now(timezone.utc) - edited
    if age < -timedelta(minutes=5):
        raise ValueError(f"Future layer edit {edited.isoformat()}")
    query = url + "/query?where=1%3D1&"
    index = fetch(query + "returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != oid or not isinstance(ids, list) or len(ids) > 10000
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("Invalid bridge ID list")
    ids.sort()
    points, skipped = [], []
    for offset in range(0, len(ids), PAGE):
        batch = ids[offset:offset + PAGE]
        data = fetch(query + "outFields=" + ",".join((oid, *fields)) + "&outSR=4326&orderByFields=" + oid
                     + f"&resultOffset={offset}&resultRecordCount={PAGE}&f=geojson")
        if (data["type"] != "FeatureCollection" or data["crs"]["properties"]["name"] != "EPSG:4326"
                or not isinstance(data["features"], list) or len(data["features"]) != len(batch)
                or data.get("properties", {}).get("exceededTransferLimit", False) is not (offset + PAGE < len(ids))):
            raise ValueError("Unexpected coordinates or incomplete bridge page")
        for record, expected in zip(data["features"], batch):
            identity = record["properties"][oid]
            if (type(record["id"]) is not int or record["id"] != expected
                    or type(identity) is not int or identity != expected):
                raise ValueError("Missing or reordered bridge ID")
            try:
                points.append(point(record, oid, fields, expected))
            except (ValueError, KeyError, TypeError):
                skipped.append(expected)
    if not points:
        raise ValueError("No verifiable bridge points")
    return points, edited.isoformat().replace("+00:00", "Z"), age, skipped


def normal(value):
    return plain(value)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("layer", choices=LAYERS)
    parser.add_argument("--query", help="part of a published bridge, road, council or highway label")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(MAX.rstrip("/"), "NZ Transport Agency Waka Kotahi", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        url, title, oid, fields = LAYERS[args.layer]
        meta.update(source_url=url, layer=title, notice=NOTICE)
        if args.query is None and not args.bbox:
            raise Invalid("Supply --query or --bbox")
        if args.query is not None and not normal(args.query):
            raise Invalid("Blank --query")
        features, edited, age, skipped = load(args.layer)
        if age > timedelta(days=90):
            meta["warning"] = "Last layer edit over 90 days ago. Restrictions may be out of date."
        if skipped:
            warning = f"Partial layer. Skipped {len(skipped)} bridge points with IDs {skipped}."
            meta["warning"] = (meta.get("warning", "") + " " + warning).strip()
        count = len(features) + len(skipped)
        meta.update(latest_data=edited, source_count=count, paging_complete=True,
                    pages_read=(count + PAGE - 1) // PAGE, partial=bool(skipped), skipped_ids=skipped)
        if args.query:
            needle = normal(args.query)
            keys = [k for k in fields if k not in ("status", "maxHPMV", "removed")]
            features = [f for f in features if any(needle in normal(f["properties"][k] or "") for k in keys)]
        if args.bbox:
            w, s, e, n = args.bbox
            features = [f for f in features for x, y in [f["geometry"]["coordinates"]]
                        if w <= x <= e and s <= y <= n]
        if not features and skipped:
            raise ValueError("No match, and unreadable bridge points could match. Crossing permission unknown. "
                             + meta["warning"])
        elif not features:
            raise Invalid("No matching bridge points. Crossing permission unknown. "
                          + meta.get("warning", ""))
        meta["returned"] = len(features)
        if args.format == "geojson":
            return geojson_envelope(features, meta)
        rows = []
        for feature in features:
            x, y = feature["geometry"]["coordinates"]
            rows.append(dict(feature["properties"], longitude=x, latitude=y))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify bridge layer: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['layer']} | {m['returned']}/{m['source_count']} points, all {m['pages_read']} page(s) read.")
        print(NOTICE)
        if "warning" in m:
            print(m["warning"])
        for row in data["results"]:
            print(" | ".join(f"{k}={v}" for k, v in row.items() if v is not None))
        print(f"NZTA CC BY 4.0 | {m['source_url']} | edited {m['latest_data']} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
