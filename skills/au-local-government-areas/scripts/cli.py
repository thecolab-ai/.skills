#!/usr/bin/env python3
"""Look up ABS 2026 Local Government Areas for statistical use."""
import argparse
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "geo.abs.gov.au"
URL = f"https://{HOST}/arcgis/rest/services/ASGS2026/LGA/MapServer/0"
OWNER = "Australian Bureau of Statistics"
FIELDS = "LGA_CODE_2026,LGA_NAME_2026,STATE_NAME_2026,AREA_ALBERS_SQKM"
NOTICE = ("2026 ABS statistical approximations only. Legal boundaries may differ. "
          "Some areas are unincorporated. A point on a boundary can match multiple areas.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    area = p.add_mutually_exclusive_group(required=True)
    area.add_argument("--point", metavar="lon,lat", help="WGS84 longitude then latitude")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    area.add_argument("--search", help="part of LGA name or exact five-digit code")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    params = {"where": "AREA_ALBERS_SQKM > 0"}
    if args.search is not None:
        term = args.search.strip()
        if re.fullmatch("[0-9]{5}", term):
            params["where"] += f" AND LGA_CODE_2026 = '{term}'"
        elif re.fullmatch(r"[a-zA-Z .()'-]{1,100}", term) and any(c.isalpha() for c in term):
            literal = term.upper().replace("'", "''")
            params["where"] += f" AND UPPER(LGA_NAME_2026) LIKE '%{literal}%'"
        else:
            p.error("expected a name or five-digit LGA code")
    else:
        if args.bbox:
            coords = args.bbox
            geometry_type = "esriGeometryEnvelope"
        else:
            try:
                lon, lat = map(float, args.point.split(","))
            except ValueError:
                p.error("expected --point lon,lat")
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                p.error("invalid WGS84 point")
            coords = (lon, lat)
            geometry_type = "esriGeometryPoint"
        params.update(geometry=",".join(map(str, coords)), geometryType=geometry_type,
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    return params, args.format == "geojson"


def fetch(params, **extra):
    url = URL + "/query?" + urlencode({**params, **extra})
    data = nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=15, max_bytes=8000000)
    if "error" in data or data.get("exceededTransferLimit") or data.get("properties", {}).get("exceededTransferLimit"):
        raise ValueError("ABS query error or transfer limit, narrow the request")
    return data


def check_geometry(geometry):
    shape, coords = geometry["type"], geometry["coordinates"]
    if shape not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        raise ValueError("expected an LGA polygon")
    for polygon in ([coords] if shape == "Polygon" else coords):
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("empty polygon")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("invalid polygon ring")
            for lon, lat in ring:
                if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise ValueError("invalid WGS84 coordinates")


def lookup(params, geo):
    count = fetch(params, returnCountOnly="true", f="json")["count"]
    if type(count) is not int or count < 0:
        raise ValueError("invalid ABS count")
    if not count:
        raise InvalidInput("no mapped 2026 LGA matched, check coordinates, name or code")
    if geo and count > 5:
        raise InvalidInput(f"{count} areas matched, narrow to at most 5 for GeoJSON or query codes individually")
    page = fetch(params, outFields=FIELDS, f="geojson", outSR=4326, returnGeometry=str(geo).lower())
    features = page["features"]
    if page["type"] != "FeatureCollection" or not isinstance(features, list) or len(features) != count:
        raise ValueError("incomplete ABS response")
    rows = []
    codes = set()
    for feature in features:
        props = feature["properties"]
        code, name, state, area = (props[key] for key in FIELDS.split(","))
        if feature["type"] != "Feature" or not re.fullmatch("[0-9]{5}", code) or code in codes:
            raise ValueError("invalid or duplicate LGA code")
        if not all(isinstance(s, str) and s.strip() and "\ufffd" not in s for s in (name, state)):
            raise ValueError("missing area name or state")
        if type(area) not in (int, float) or not math.isfinite(area) or area <= 0:
            raise ValueError("invalid Albers area")
        codes.add(code)
        row = dict(lga_code=code, lga_name=name, state_or_territory=state, area_sq_km=area)
        if geo:
            check_geometry(feature["geometry"])
            row = dict(type="Feature", properties=row, geometry=feature["geometry"])
        rows.append(row)
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    try:
        params, geo = arguments(argv)
        rows = lookup(params, geo)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid ABS data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data="2026")
    meta.update(total_count=len(rows), paging_finished=True, warning=NOTICE)
    if geo:
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | {NOTICE}\nAll {len(rows)} matches")
        for r in rows:
            print(f"{r['lga_code']} | {r['lga_name']} | {r['state_or_territory']} | {r['area_sq_km']} km²")
    return 0


if __name__ == "__main__":
    sys.exit(main())
