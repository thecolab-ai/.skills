#!/usr/bin/env python3
"""Query Queensland state school catchment polygons intersecting a point or box."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Society/SchoolsAndSchoolCatchments/MapServer"
OWNER = "State of Queensland (Department of Education)"
LAYERS = {
    "primary": (1, "Primary state school catchments"),
    "junior": (2, "Junior secondary school catchments"),
    "senior": (3, "Senior secondary state school catchments"),
}
NOTICE = ("Positional accuracy has not been independently verified. "
          "Mapped intersections do not establish enrolment eligibility.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch(url, **params):
    data = nzfetch.fetch_json(url + "?" + urlencode(params), allowed_hosts={"spatial-gis.information.qld.gov.au"},
                              max_bytes=8_000_000, timeout=15)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("service error or transfer limit reached")
    return data


def spatial(args):
    if bool(args.point) == bool(args.bbox):
        raise InvalidInput("supply --point LON LAT or --bbox west,south,east,north")
    if args.point:
        x, y = args.point
        if not (137 <= x <= 155 and -30 <= y <= -9):
            raise InvalidInput("expected longitude then latitude near Queensland")
    return dict(geometry=",".join(map(str, args.point or args.bbox)),
                geometryType="esriGeometryPoint" if args.point else "esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326)


def check_shape(geometry):
    coords = geometry["coordinates"]
    if geometry["type"] not in ("Polygon", "MultiPolygon") or not coords:
        raise ValueError("expected catchment polygon geometry")
    for polygon in ([coords] if geometry["type"] == "Polygon" else coords):
        if not polygon:
            raise ValueError("empty polygon")
        for ring in polygon:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("broken polygon ring")
            for x, y in ring:
                if not (137 <= x <= 155 and -30 <= y <= -9):
                    raise ValueError("invalid catchment coordinates")


def validate(data, ids, today):
    features = data["features"]
    if data["type"] != "FeatureCollection" or not isinstance(features, list) or len(features) != len(ids):
        raise ValueError("catchment count changed")
    dates, seen = set(), set()
    for feature in features:
        row = feature["properties"]
        number = row["objectid"]
        if (feature["type"] != "Feature" or type(number) is not int or feature["id"] != number
                or not all(isinstance(row[k], str) and row[k].strip() for k in
                           ("centre_name", "centre_code", "data_currency", "source", "disclaimer"))):
            raise ValueError("missing catchment fields")
        check_shape(feature["geometry"])
        dates.add(datetime.strptime(row["data_currency"], "%d/%m/%Y").date())
        seen.add(number)
    if seen != set(ids) or len(dates) != 1:
        raise ValueError("inconsistent features or dates")
    updated, = dates
    if updated > today:
        raise ValueError("future catchment data date")
    return features, updated


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("level", choices=LAYERS)
    parser.add_argument("--point", type=float, nargs=2, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(ROOT, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        params = spatial(args)
        today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
        layer, name = LAYERS[args.level]
        url = f"{ROOT}/{layer}"
        meta = provenance(url, OWNER, licence="CC BY 4.0")
        info = fetch(url, f="json")
        if info["name"] != name or info["id"] != layer or info["geometryType"] != "esriGeometryPolygon":
            raise ValueError("unexpected layer")
        index = fetch(url + "/query", **params, returnIdsOnly="true", f="json")
        ids = index["objectIds"]
        if ids is None:  # ArcGIS returns null for no intersections.
            ids = []
        if (index["objectIdFieldName"] != "objectid" or not isinstance(ids, list)
                or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids)):
            raise ValueError("missing or duplicate catchment identifiers")
        if not ids:
            raise InvalidInput("no mapped intersection, coverage unknown")
        if len(ids) > min(50, info["maxRecordCount"]):
            raise InvalidInput("too many catchments, choose a smaller box")
        data = fetch(url + "/query", **params, outSR=4326, returnGeometry="true", outFields="*", f="geojson")
        features, updated = validate(data, ids, today)
        stale = updated.year < today.year
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
        meta.update(layer=name, total=len(ids), returned=len(features), paging_complete=True,
                    stale=stale, warning=("Prior-year data. " if stale else "") + NOTICE)
        if args.format == "geojson":
            return geojson_envelope(features, meta)
        return result_envelope([f["properties"] for f in features], meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Queensland timezone unavailable", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "Queensland map request failed, coverage unknown", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify school catchments: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
