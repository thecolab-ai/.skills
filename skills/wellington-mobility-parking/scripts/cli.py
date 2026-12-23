#!/usr/bin/env python3
"""Find Wellington City Council mobility parking points and recorded restrictions."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

LAYER = "https://gis.wcc.govt.nz/arcgis/rest/services/Transportation/Parking_Spaces/MapServer/4"
QUERY = LAYER + "/query?where=1%3D1&"
IDS = QUERY + "returnIdsOnly=true&f=json"
POINTS = QUERY + "outFields=*&outSR=4326&f=json"
NOTICE = "Mapped capacity only. Vacancy and data currency unknown. Times are local to Wellington."
FIELDS = ("class", "time_restriction", "start_day", "end_day", "start_time", "end_time")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"gis.wcc.govt.nz"}, timeout=10, max_bytes=2_000_000)
    require(isinstance(data, dict) and "error" not in data, "Invalid ArcGIS response or service error")
    require(data.get("exceededTransferLimit", False) is False, "Partial ArcGIS response")
    return data


def restrictions(attrs):
    # WCC's number_of_restrictions can be lower than the populated slot count.
    rules = []
    for slot in [*range(1, 8), "other_times"]:
        row = {}
        for field in FIELDS:
            key = f"{field}_{slot}"
            if key == "time_restriction_other_times":
                key = "time_restriction_other_time"
            value = attrs[key]
            require(value is None or isinstance(value, str), f"Invalid {key}")
            row[field] = value
        if any(row.values()):
            rules.append({"slot": slot, **row})
    require(not any(re.fullmatch(r"class_(?![1-7]$)\d+", k) for k in attrs), "Unexpected restriction slot")
    require(rules and rules[0]["slot"] == 1 and rules[0]["class"] in ("Mobility", "Metered Mobility"),
            "Missing mobility classification")
    return rules


def point(feature):
    a, geom = feature["attributes"], feature["geometry"]
    x, y = geom["x"], geom["y"]
    require(174 < x < 176 and -42 < y < -40, "Invalid Wellington point")
    row = {k: a[k] for k in ("GIS_ID", "road_id", "orientation", "meter", "school_terms",
                              "number_of_cars", "carpark_owner", "parking_area", "notes",
                              "Location_description", "applies_at_all_times", "at_other_times_stated",
                              "number_of_restrictions")}
    for key in ("road_id", "GIS_ID"):
        require(isinstance(row[key], str) and row[key].strip(), f"Missing {key}")
    require(type(a["number_of_cars"]) is int and a["number_of_cars"] > 0, "Invalid capacity")
    require(type(a["number_of_restrictions"]) is int and a["number_of_restrictions"] >= 0,
            "Invalid restriction count")
    for key in ("meter", "school_terms", "applies_at_all_times"):
        require(a[key] in ("Yes", "No"), f"Invalid {key}")
    rules = restrictions(a)
    recorded = sum(r["slot"] != "other_times" for r in rules)
    installed = a["install_date"]
    require(installed is None or type(installed) is int, "Invalid installation date")
    return dict(row, longitude=x, latitude=y, restrictions=rules,
                count_mismatch=recorded != a["number_of_restrictions"],
                installed_utc=None if installed is None else
                datetime.fromtimestamp(installed / 1000, timezone.utc).isoformat())


def inventory():
    ids = fetch(IDS)["objectIds"]
    require(isinstance(ids, list) and ids and all(type(i) is int for i in ids)
            and len(set(ids)) == len(ids), "Missing or duplicate object IDs")
    data = fetch(POINTS)
    require(data["geometryType"] == "esriGeometryPoint" and data["spatialReference"]["wkid"] == 4326,
            "Expected WGS84 points")
    features = data["features"]
    require(len(features) == len(ids) and {f["attributes"]["OBJECTID"] for f in features} == set(ids),
            "Partial or changing inventory, object IDs differ")
    rows = [point(f) for f in features]
    require(len(set(r["GIS_ID"] for r in rows)) == len(rows), "Duplicate parking locations")
    return rows


def meta():
    return provenance(POINTS, "Wellington City Council", licence="CC BY 4.0")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--street", help="case-insensitive substring of WCC road name")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.street is not None and not args.street.strip():
            raise InvalidInput("Provide a street name")
        rows = inventory()
        total = len(rows)
        if args.street:
            rows = [r for r in rows if args.street.strip().casefold() in r["road_id"].casefold()]
            if not rows:
                raise InvalidInput("No matching WCC mobility parking street. Try a shorter name.")
        if args.bbox:
            west, south, east, north = args.bbox
            rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        info = dict(meta(), id_source_url=IDS, source_count=total, matched_locations=len(rows),
                    mapped_spaces=sum(r["number_of_cars"] for r in rows), paging_complete=True,
                    latest_data="unknown", time_zone="Pacific/Auckland", notice=NOTICE)
        if args.format == "geojson":
            features = []
            for row in rows:
                coords = [row.pop("longitude"), row.pop("latitude")]
                features.append({"type": "Feature", "properties": row,
                                 "geometry": {"type": "Point", "coordinates": coords}})
            return geojson_envelope(features, info)
        return result_envelope(rows, info)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify WCC mobility parking data: {exc}", meta())


def show(data):
    info = data["meta"]
    print(f"Wellington City Council | {info['source_url']} | retrieved {info['retrieved_at']}")
    print(f"{info['mapped_spaces']} mapped spaces at {info['matched_locations']} of "
          f"{info['source_count']} locations. {NOTICE}")
    for r in data["results"]:
        print(f"\n{r['road_id']} ({r['GIS_ID']}) | {r['longitude']}, {r['latitude']} | "
              f"{r['number_of_cars']} spaces | {r['orientation']} | meter {r['meter']}")
        print(f"  Owner {r['carpark_owner']} | school terms {r['school_terms']} | "
              f"all times {r['applies_at_all_times']} | installed {r['installed_utc'] or 'unknown'}")
        for text in (r["notes"], r["Location_description"]):
            if text:
                print(" ", text)
        if r["count_mismatch"]:
            print("  WCC restriction count differs from populated slots. Showing all slots.")
        for rule in r["restrictions"]:
            print(f"  {rule['slot']} | " + " | ".join(rule[k] or "unknown" for k in FIELDS))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or "--format=geojson" in argv or "geojson" in argv and "--format" in argv:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
