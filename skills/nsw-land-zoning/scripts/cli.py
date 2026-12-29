#!/usr/bin/env python3
"""Query NSW land zoning polygons intersecting a point or box."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/Planning/EPI_Primary_Planning_Layers/MapServer/2"
OWNER = "NSW Department of Planning, Housing and Infrastructure"
LICENCE = "Creative Commons Attribution (version unspecified)"
NAME = "Land Zoning"
NOTICE = ("Mapped zones only. Current planning status, applicable controls and permitted uses unknown. "
          "Intersections can include boundaries and do not identify a parcel.")
REQUIRED = ["EPI_NAME", "EPI_TYPE", "SYM_CODE", "LAY_CLASS"]
OPTIONAL = ["LGA_NAME", "AMENDMENT", "PURPOSE", "LEGIS_REF_AREA", "LEGIS_REF_CLAUSE", "LEGIS_REF_VALUE", "PCO_REF_KEY"]
DATES = ["PUBLISHED_DATE", "COMMENCED_DATE", "CURRENCY_DATE"]
FIELDS = ["OBJECTID", "MAP_TYPE", *REQUIRED, *OPTIONAL, *DATES]


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch(url, **params):
    data = nzfetch.fetch_json(url + "?" + urlencode(params), allowed_hosts={"mapprod3.environment.nsw.gov.au"},
                              max_bytes=8_000_000, timeout=15, same_page=True)
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict) and error.get("code") in (401, 403, 429, 498, 499):
        raise nzfetch.Blocked(f"ArcGIS refused request (code {error['code']})")
    empty_page.no_error(data)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("service error or transfer limit reached")
    return data


def near_nsw(x, y):
    # The layer extends east to Lord Howe Island and nearby islets.
    return 140 <= x <= 159.5 and -38 <= y <= -27


def spatial(args):
    if bool(args.point) == bool(args.bbox):
        raise InvalidInput("supply --point LON LAT or --bbox west,south,east,north")
    for x, y in ([args.point] if args.point else (args.bbox[:2], args.bbox[2:])):
        if not near_nsw(x, y):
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
                if not near_nsw(x, y):
                    raise ValueError("invalid mapped coordinates")


def validate(data, ids, today, geo):
    features = data["features"]
    if not isinstance(features, list) or len(features) != len(ids):
        raise ValueError("unexpected polygon count")
    if geo and data["type"] != "FeatureCollection":
        raise ValueError("unexpected geometry response")
    dates, seen, rows = [], set(), []
    for feature in features:
        row = feature["properties" if geo else "attributes"]
        oid = row["OBJECTID"]
        if (type(oid) is not int or row["MAP_TYPE"] != "LZN"
                or any(not isinstance(row[k], str) or not row[k].strip() for k in REQUIRED)
                or any(row[k] is not None and not isinstance(row[k], str) for k in OPTIONAL)):
            raise ValueError("invalid zone or instrument fields")
        if row["LGA_NAME"] is not None and not row["LGA_NAME"].strip():
            row["LGA_NAME"] = None
        if geo:
            if feature["type"] != "Feature" or feature["id"] != oid:
                raise ValueError("unexpected feature")
            check_shape(feature["geometry"])
        for key in DATES:
            stamp = row[key]
            if stamp is None and key != "CURRENCY_DATE":
                row[key + "_UTC"] = None
                continue
            if type(stamp) is not int or stamp % 86_400_000 or stamp <= 0:
                raise ValueError(f"invalid {key} timestamp")
            day = datetime.fromtimestamp(stamp / 1000, timezone.utc).date()
            row[key + "_UTC"] = day.isoformat()
            if key == "CURRENCY_DATE":
                if day > today:
                    raise ValueError("future currency date")
                dates.append(day)
                row["stale"] = (today - day).days > 365
        seen.add(oid)
        rows.append(row)
    if seen != set(ids):
        raise ValueError("polygon identifiers changed")
    return features if geo else rows, max(dates)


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
        if info["name"] != NAME or info["id"] != 2 or info["geometryType"] != "esriGeometryPolygon":
            raise ValueError("unexpected layer")
        index = fetch(URL + "/query", **params, returnIdsOnly="true", f="json")
        ids = index["objectIds"]
        if index["objectIdFieldName"] != "OBJECTID":
            raise ValueError("missing polygon ID field")
        if ids is None:  # ArcGIS returns null for an empty intersection.
            ids = []
        if (not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("missing or duplicate polygon identifiers")
        if len(ids) > min(50, info["maxRecordCount"]):
            raise InvalidInput("too many polygons, choose a smaller box")
        geo = args.format == "geojson"
        data = fetch(URL + "/query", **params, outSR=4326, returnGeometry=str(geo).lower(),
                     outFields=",".join(FIELDS),
                     f="geojson" if geo else "json")
        if not ids:
            if data["features"] != []:
                raise ValueError("polygons returned without identifiers")
            # Two empty lists prove nothing, so ask the service to state its own count.
            count = fetch(URL + "/query", **params, returnCountOnly="true", f="json")["count"]
            if type(count) is not int or count != 0:
                raise ValueError("empty intersection not confirmed by the service count")
            meta.update(layer=NAME, total=0, returned=0, paging_complete=True, stale=False,
                        warning="No mapped intersection listed. Coverage and zone unknown. " + NOTICE)
            return geojson_envelope([], meta) if geo else result_envelope([], meta)
        results, updated = validate(data, ids, datetime.now(timezone.utc).date(), geo)
        stale = any((r["properties"] if geo else r)["stale"] for r in results)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(layer=NAME, total=len(ids), returned=len(results), paging_complete=True,
                    stale=stale, warning=("Some updates exceed one year. " if stale else "") + NOTICE)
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
        return error_envelope(6, f"Cannot verify zoning map: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
