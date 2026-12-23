#!/usr/bin/env python3
"""Look up Christchurch City Council off-street parking records."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

LAYER = "https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/MapServer/8"
QUERY = LAYER + "/query?where=1%3D1&"
IDS = QUERY + "returnIdsOnly=true&f=json"
POINTS = QUERY + "outFields=*&outSR=4326&f=json"
NOTICE = ("Inventory only. Current prices, hours and vacancies are unknown. "
          "Missing amounts are not free parking. Times are local to Christchurch.")
COUNTS = ("CasualSpaces", "MobilitySpaces", "EVSpaces", "MotorcycleSpaces", "ReservedSpaces", "LoadingZones")
TEXT = ("Access", "Website", "CasualRate", "NightRate", "AllDayRate", "HoursOfOperation",
        "TimeLimit", "AdditionalInformation", *(k + "Details" for k in COUNTS))
REQUIRED = ("Name", "Address", "Type", "ManagedBy", "ServiceStatus")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"gis.ccc.govt.nz"}, timeout=10, max_bytes=2_000_000)
    require(isinstance(data, dict) and "error" not in data, "Invalid ArcGIS response or service error")
    require(data.get("exceededTransferLimit", False) is False, "Partial ArcGIS response")
    return data


def point(feature, now):
    attrs = feature["attributes"]
    x, y = feature["geometry"]["x"], feature["geometry"]["y"]
    require(171 < x < 174 and -45 < y < -43, "Unexpected Christchurch coordinates")
    row = {k: attrs[k] for k in (*REQUIRED, *TEXT, *COUNTS, "TotalParkingSpaces", "ParkingOffStreetID")}
    for key in REQUIRED:
        require(isinstance(row[key], str) and row[key].strip(), f"Missing {key}")
    for key in TEXT:
        require(row[key] is None or isinstance(row[key], str), f"Invalid {key}")
        row[key] = (row[key] or "").strip() or None
    invalid = {}
    for key in (*COUNTS, "TotalParkingSpaces"):
        require(type(row[key]) is int or row[key] is None, f"Invalid {key}")
        if row[key] is not None and row[key] < 0:
            invalid[key] = row[key]
            row[key] = None
    row["invalid_source_counts"] = invalid
    ms = attrs["LastEditDate"]
    require(type(ms) is int and ms > 0, "Invalid LastEditDate")
    edited = datetime.fromtimestamp(ms / 1000, timezone.utc)
    require(edited <= now + timedelta(minutes=5), "Future edit timestamp")
    return dict(row, longitude=x, latitude=y, last_edited=edited.isoformat().replace("+00:00", "Z"),
                older_than_year=now - edited > timedelta(days=365))


def inventory():
    ids = fetch(IDS)["objectIds"]
    require(isinstance(ids, list) and ids and all(type(i) is int for i in ids)
            and len(set(ids)) == len(ids), "Missing or duplicate object IDs")
    data = fetch(POINTS)
    require(data["geometryType"] == "esriGeometryPoint" and data["spatialReference"]["wkid"] == 4326,
            "Expected WGS84 points")
    features = data["features"]
    require(len(features) == len(ids) and {f["attributes"]["ParkingOffStreetID"] for f in features} == set(ids),
            "Partial or changing inventory, object IDs differ")
    now = datetime.now(timezone.utc)
    return [point(f, now) for f in features]


def meta():
    return provenance(POINTS, "Christchurch City Council", licence="CC BY 4.0")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="substring of a car park name, address or entrance")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not args.query.strip():
            raise InvalidInput("Provide a non-empty query")
        rows = inventory()
        total = len(rows)
        latest = max(r["last_edited"] for r in rows)
        if args.query:
            needle = args.query.strip().casefold()
            rows = [r for r in rows if any(needle in (r[k] or "").casefold()
                                           for k in ("Name", "Address", "Access"))]
            if not rows:
                raise InvalidInput("No matching council listing. Try a shorter name or street.")
        if args.bbox:
            west, south, east, north = args.bbox
            rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        info = dict(meta(), id_source_url=IDS, source_count=total, matched_locations=len(rows),
                    paging_complete=True,
                    latest_data=latest, currency="NZD", time_zone="Pacific/Auckland", notice=NOTICE)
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
        return error_envelope(6, f"Cannot verify Christchurch parking data: {exc}", meta())


def show(data):
    info = data["meta"]
    print(f"Christchurch City Council | {info['source_url']} | retrieved {info['retrieved_at']}")
    print(f"{info['matched_locations']} of {info['source_count']} locations, NZD. {NOTICE}")
    for r in data["results"]:
        print(f"\n{r['Name']} | {r['Address']} | {r['longitude']}, {r['latitude']}")
        print(f"  {r['ManagedBy']} | {r['ServiceStatus']} | edited {r['last_edited']}"
              + (" (over a year ago)" if r["older_than_year"] else ""))
        for key in ("Access", "HoursOfOperation", "TimeLimit", "CasualRate", "AllDayRate", "NightRate"):
            print(f"  {key}: {r[key] or 'unknown'}")
        if r["invalid_source_counts"]:
            print("  Invalid counts in source:", r["invalid_source_counts"])
        print("  TotalParkingSpaces:", r["TotalParkingSpaces"] if r["TotalParkingSpaces"] is not None else "unknown")
        for key in COUNTS:
            print(f"  {key}: {r[key] if r[key] is not None else 'unknown'} {r[key + 'Details'] or ''}".rstrip())
        for key in ("AdditionalInformation", "Website"):
            if r[key]:
                print(" ", r[key])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
