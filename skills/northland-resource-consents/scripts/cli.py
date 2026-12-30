#!/usr/bin/env python3
"""Read mapped Northland resource consent records by IRIS reference or WGS84 box."""
import argparse
import html
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import math
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://services2.arcgis.com/J8errK5dyxu7Xjf7/arcgis/rest/services/Resource_Consents_/FeatureServer"
ITEM = "51ce8cc70b454bd6bf3c6a1c1197842e"
OWNER = "Northland Regional Council"
LICENCE = "© Northland Regional Council. Attribution and non-commercial use only."
FIELDS = ["OBJECTID", "IRISID", "ActivityType", "ActivitySubType", "CurrentStatus"]
KINDS = [("Point", "esriGeometryPoint"), ("Line", "esriGeometryPolyline"), ("Polygon", "esriGeometryPolygon")]
BATCH = 40
LIMIT = 200


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    # A canonical redirect may reorder or re-encode parameters. Keep duplicates and blanks.
    expected, actual = urlsplit(url), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.fragment or actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Redirect changed the source or query")
    return json.loads(body.decode("utf-8"))


def check_service(data):
    if not isinstance(data, dict) or "error" not in data:
        return
    code = data["error"].get("code") if isinstance(data["error"], dict) else None
    if code in (401, 403, 429, 498, 499):
        raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
    if type(code) is int and 500 <= code < 600:
        raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    raise ValueError("ArcGIS rejected the request")


def get(path, **params):
    url = URL + path + "?" + urlencode(params)
    data = fetch_json(url, allowed_hosts={"services2.arcgis.com"}, max_bytes=4_000_000, timeout=15)
    check_service(data)
    if (not isinstance(data, dict) or data.get("exceededTransferLimit", False) is not False
            or data.get("properties", {}).get("exceededTransferLimit")):
        raise ValueError("ArcGIS error or truncated response")
    return data


def dates(now):
    layers = get("/layers", f="json")["layers"]
    if len(layers) != len(KINDS):
        raise ValueError("Changed layer count")
    result = []
    for i, (name, kind) in enumerate(KINDS):
        layer = layers[i]
        if (layer["id"] != i or layer["serviceItemId"] != ITEM or layer["geometryType"] != kind
                or layer["name"] != f"Resource Consents ({name})" or layer["objectIdField"] != "OBJECTID"
                or not set(FIELDS) <= {field["name"] for field in layer["fields"]}):
            raise ValueError("Changed consent layer identity or fields")
        ms = layer["editingInfo"]["dataLastEditDate"]
        if type(ms) is not int or ms < 1_000_000_000_000:
            raise ValueError("Invalid data edit timestamp")
        stamp = datetime.fromtimestamp(ms / 1000, timezone.utc)
        if stamp > now:
            raise ValueError("Future layer edit")
        result.append(stamp)
    return result


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def geometry_ok(geom, i):
    kind, coords = geom["type"], geom["coordinates"]

    def point(p):
        return (isinstance(p, list) and len(p) == 2 and all(type(x) in (float, int) and math.isfinite(x) for x in p)
                and -180 <= p[0] <= 180 and -90 <= p[1] <= 90)

    def line(path):
        return isinstance(path, list) and len(path) >= 2 and all(map(point, path))

    def polygon(rings):
        return (isinstance(rings, list) and bool(rings)
                and all(line(r) and len(r) >= 4 and r[0] == r[-1] for r in rings))

    if not isinstance(coords, list) or not coords:
        return False
    if i == 0:
        return kind == "Point" and point(coords)
    base, check = ("LineString", line) if i == 1 else ("Polygon", polygon)
    return (kind == base and check(coords)) or (kind == "Multi" + base and all(map(check, coords)))


def read_layer(i, spatial, stamp, remaining, skipped):
    path = f"/{i}/query"
    index = get(path, **spatial, f="json", returnIdsOnly="true")
    ids = index["objectIds"]
    if not ids and index.keys() - {"objectIdFieldName", "objectIds", "count", "exceededTransferLimit"}:
        raise ValueError("Unrecognised empty ID response")
    if "count" in index and (type(index["count"]) is not int or index["count"] != len(ids)):
        raise ValueError("Inconsistent map count")
    if (index["objectIdFieldName"] != "OBJECTID" or not isinstance(ids, list)
            or not all(type(k) is int and k > 0 for k in ids) or len(ids) != len(set(ids))):
        raise ValueError("Invalid layer ID index")
    if len(ids) > remaining:
        raise Invalid(f"Over {LIMIT} map features. Use a smaller box.")
    ids.sort()
    features = []
    for start in range(0, len(ids), BATCH):
        batch = ids[start:start + BATCH]
        page = get(path, **spatial, f="geojson", objectIds=",".join(map(str, batch)), outSR=4326,
                   outFields=",".join(FIELDS), returnGeometry="true")
        if (page["type"] != "FeatureCollection" or page["crs"]["properties"]["name"] != "EPSG:4326"
                or not isinstance(page["features"], list) or len(page["features"]) != len(batch)):
            raise ValueError("Changed coordinate system or incomplete consent batch")
        remaining_ids = set(batch)
        for f in page["features"]:
            if not isinstance(f, dict) or type(f.get("id")) is not int:
                continue
            oid = f["id"]
            if oid not in remaining_ids:
                raise ValueError("Unexpected or duplicate consent feature")
            remaining_ids.remove(oid)
            try:
                p = f["properties"]
                if (f["type"] != "Feature" or type(p["OBJECTID"]) is not int or p["OBJECTID"] != oid
                        or set(p) != set(FIELDS) or not geometry_ok(f["geometry"], i)
                        or any(v is not None and (not isinstance(v, str) or not v.strip() or "�" in v)
                               for v in (p[k] for k in FIELDS[1:]))):
                    raise ValueError("Invalid consent feature")
            except (KeyError, ValueError, TypeError, OverflowError):
                skipped.append(f"{KINDS[i][0]} {oid}")
                continue
            props = dict(layer=KINDS[i][0], object_id=oid, reference=p["IRISID"],
                         activity=p["ActivityType"], subtype=p["ActivitySubType"],
                         recorded_status=p["CurrentStatus"], layer_edited_at=stamp.isoformat(),
                         source_url=f"{URL}/{i}")
            if i == 0:
                props["longitude"], props["latitude"] = f["geometry"]["coordinates"]
            features.append(dict(type="Feature", id=f"{i}-{oid}", geometry=f["geometry"], properties=props))
        skipped.extend(f"{KINDS[i][0]} {oid}" for oid in sorted(remaining_ids))
    return features


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reference", help="full IRIS reference such as AUT.033848.01.01")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not args.bbox and args.reference is None:
            raise Invalid("Supply --bbox west,south,east,north or --reference")
        spatial = {}
        reference = None
        if args.reference is not None:
            reference = plain(args.reference).upper()
            if re.fullmatch(r"AUT[. ]\d{6}[. ]\d{2}[. ]\d{2}", reference):
                reference = reference.replace(" ", ".")
            # Some published IDs contain an explicit "IN ERROR" prefix.
            # Keep the entire label in the equality filter, including spaces.
            if not re.fullmatch(r"[A-Z0-9][A-Z0-9./ ]{0,39}", reference):
                raise Invalid("Supply a full IRIS reference")
            spatial["where"] = f"UPPER(IRISID) = '{reference}'"
        if args.bbox:
            west, south, east, north = (Decimal(str(coord)) for coord in args.bbox)
            if max(east - west, north - south) > Decimal("0.1"):
                raise Invalid("Use a smaller box, maximum 0.1 degrees per side")
            spatial.update(geometry=",".join(map(str, args.bbox)), geometryType="esriGeometryEnvelope",
                           inSR=4326, spatialRel="esriSpatialRelIntersects")
        now = datetime.now(timezone.utc)
        stamps = dates(now)
        features, layers, skipped = [], [], []
        for i, stamp in enumerate(stamps):
            before = len(skipped)
            found = read_layer(i, spatial, stamp, LIMIT - len(features) - before, skipped)
            features.extend(found)
            layers.append(dict(layer=KINDS[i][0], count=len(found), skipped_count=len(skipped) - before,
                               edited_at=stamp.isoformat()))
        rows = [f["properties"] for f in features]
        if reference and any(plain(r["reference"]).upper() != reference for r in rows):
            raise ValueError("Council returned a different reference")
        if skipped and not rows:
            raise ValueError(f"Skipped {len(skipped)} malformed features {skipped}")
        warning = "Map snapshot only. Current status, individual dates and coverage unknown. Null fields are unknown."
        if skipped:
            warning += f" Partial result. Skipped {len(skipped)} malformed features " + ", ".join(skipped) + "."
        empty = [layer["layer"] for layer in layers if not layer["count"] and not layer["skipped_count"]]
        if empty:
            warning += " None listed for " + ", ".join(empty) + "."
        if now - min(stamps) > timedelta(days=2):
            warning = "Possibly stale. Layer edits older than two days despite advertised nightly updates. " + warning
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=max(stamps).isoformat())
        meta.update(bbox=args.bbox, reference=reference, skipped_count=len(skipped), skipped_ids=skipped,
                    layers=layers, total=len(rows), paging_complete=True,
                    distinct_known_references=len({p["reference"] for p in rows if p["reference"]}), warning=warning)
        return geojson_envelope(features, meta) if args.format == "geojson" else result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Unexpected response from the council service.", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify council consent data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", m["retrieved_at"])
        print(m["total"], "mapped features, all batches,", m["distinct_known_references"], "distinct known references")
        print(m["warning"])
        for layer in m["layers"]:
            print(layer["layer"], layer["count"], "edited", layer["edited_at"])
        for r in data["results"]:
            print(*(r[k] if r[k] is not None else "unknown" for k in
                    ("layer", "object_id", "reference", "activity", "subtype", "recorded_status")), sep=" | ", end="")
            print(f" | {r['longitude']}, {r['latitude']}" if r["layer"] == "Point" else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
