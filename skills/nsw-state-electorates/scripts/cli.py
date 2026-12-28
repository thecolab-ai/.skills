#!/usr/bin/env python3
"""Find NSW state electoral districts intersecting a WGS84 point or rectangle."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "mapprod3.environment.nsw.gov.au"
URL = "https://" + HOST + "/arcgis/rest/services/EDP/Administrative_Boundaries/MapServer/2"
OWNER = "NSW Spatial Services"
LICENCE = "Creative Commons Attribution. NSW Spatial Services. Layer © Land and Property Information 2015."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def point(value):
    try:
        x, y = map(float, value.split(","))
        if -180 <= x <= 180 and -90 <= y <= 90:
            return x, y
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use WGS84 longitude,latitude in decimal degrees")


def query(params, **options):
    url = URL + "/query?" + urlencode({**params, **options})
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=25, max_bytes=16_000_000, same_page=True)
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict) and error.get("code") in (401, 403, 429, 498, 499):
        raise nzfetch.Blocked(f"ArcGIS refused request (code {error['code']})")
    empty_page.no_error(data)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("ArcGIS did not return district data")
    return data


def polygon(geom):
    if not isinstance(geom, dict) or geom.get("type") not in {"Polygon", "MultiPolygon"}:
        return False
    parts = geom.get("coordinates")
    if geom["type"] == "Polygon":
        parts = [parts]
    if not isinstance(parts, list) or not parts:
        return False
    for part in parts:
        if not isinstance(part, list) or not part:
            return False
        for ring in part:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return False
            for pair in ring:
                if (not isinstance(pair, list) or len(pair) != 2 or any(type(v) not in (int, float) for v in pair)
                        or not -180 <= pair[0] <= 180 or not -90 <= pair[1] <= 90):
                    return False
    return True


def read(params, spatial):
    check = query(params, returnIdsOnly="true", f="json")
    if check.get("objectIdFieldName") != "OBJECTID" or check.get("exceededTransferLimit"):
        raise ValueError("Unverified district ID list")
    ids = check["objectIds"]
    if ids is None:  # ArcGIS returns null for an empty intersection.
        ids = []
    if (not isinstance(ids, list) or not all(type(i) is int and i > 0 for i in ids)
            or len(ids) != len(set(ids))):
        raise ValueError("Invalid district IDs")
    page = query(params, outFields="OBJECTID,DISTRICTNAME,LASTUPDATE",
                 returnGeometry=str(spatial).lower(), f="geojson")
    records = page["features"]
    if page.get("type") != "FeatureCollection" or not isinstance(records, list) or page.get("crs"):
        raise ValueError("Expected WGS84 features")
    expected = set(ids)
    seen = Counter(f["id"] for f in records if isinstance(f, dict) and type(f.get("id")) is int)
    rows, skipped = [], []
    for pos, f in enumerate(records, 1):
        try:
            oid = f["id"]
            p = f["properties"]
            name = p["DISTRICTNAME"]
            stamp = p["LASTUPDATE"]
            if (f["type"] != "Feature" or type(oid) is not int or oid not in expected or seen[oid] != 1
                    or type(p["OBJECTID"]) is not int or p["OBJECTID"] != oid
                    or not re.fullmatch(r"[A-Za-z][A-Za-z '-]*", name)):
                raise ValueError("Invalid or duplicate district")
            if type(stamp) is not int or not 1_000_000_000_000 <= stamp <= datetime.now(timezone.utc).timestamp() * 1000:
                raise ValueError("Invalid LASTUPDATE")
            updated = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
            row = dict(object_id=oid, district=name, last_update_utc=updated)
            if spatial:
                if not polygon(f["geometry"]):
                    raise ValueError("Missing or invalid polygon")
                row = dict(type="Feature", id=oid, geometry=f["geometry"], properties=row)
            rows.append(row)
        except (KeyError, TypeError, ValueError):
            skipped.append(f"Feature {pos}")
    skipped.extend(f"Missing OBJECTID {i}" for i in sorted(expected - seen.keys()))
    complete = not expected - seen.keys()
    meta = provenance(URL, OWNER, licence=LICENCE)
    if rows:
        meta["latest_data"] = max((x["properties"] if spatial else x)["last_update_utc"] for x in rows)
    meta.update(total=len(ids), returned=len(rows), paging_complete=complete,
                partial=bool(skipped or not complete), skipped_count=len(skipped), skipped=skipped)
    if not rows:
        if ids or records or not complete:
            return error_envelope(6, "No verifiable district records", meta)
        meta["notice"] = "The source lists no NSW state district intersecting this location. Coverage and district unknown."
    return (geojson_envelope if spatial else result_envelope)(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    area = parser.add_mutually_exclusive_group(required=True)
    area.add_argument("--point", type=point, metavar="lon,lat")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    parser.add_argument("--format", choices=["json", "geojson"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        params = dict(geometry=",".join(map(str, args.point or args.bbox)),
                      geometryType="esriGeometryPoint" if args.point else "esriGeometryEnvelope",
                      inSR=4326, outSR=4326, spatialRel="esriSpatialRelIntersects")
        return read(params, args.format == "geojson")
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.ResponseTooLarge:
        return error_envelope(5, "District boundaries too large. Request JSON without geometry or a smaller area.",
                              provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify state district response: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", m["retrieved_at"])
        print("NSW state districts", m["returned"], "of", m["total"])
        if "notice" in m:
            print(m["notice"])
        if m["partial"]:
            print("Partial. Paging complete", m["paging_complete"], "skipped", m["skipped"])
        for row in data["results"]:
            print(row["district"], "record updated", row["last_update_utc"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
