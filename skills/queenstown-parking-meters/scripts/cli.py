#!/usr/bin/env python3
"""Read Queenstown Lakes District Council's parking meter inventory."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/AWM_Parking_Meters/FeatureServer/0"
OWNER = "Queenstown Lakes District Council"
FIELDS = ("objectid,road_id,side,carpark_name,parking_type,asset_status,tariff,days_of_operation,"
          "hours_of_operation,max_stay_minutes,max_stay_hours,public_hol_free,chgd_on,EditDate")
SOURCE = ROOT + "/query?" + urlencode(dict(f="json", where="1=1", outFields=FIELDS,
                                           returnGeometry="true", outSR=4326))
IDS = ROOT + "/query?f=json&where=1%3D1&returnIdsOnly=true"
NOTE = ("Council inventory marked In Use. Availability and current restrictions unknown. "
        "Last sync unknown. Layer edit is not a tariff effective date. Displayed maximum hours may be rounded.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    obj = nzfetch.fetch_json(url, allowed_hosts={"services1.arcgis.com"}, timeout=12, max_bytes=1_000_000)
    require(isinstance(obj, dict) and "error" not in obj and obj.get("exceededTransferLimit", False) is False,
            "Incomplete response or ArcGIS error")
    return obj


def instant(ms):
    require(type(ms) is int and ms > 0, "Invalid edit timestamp")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def meter(feature, edited):
    a = feature["attributes"]
    row = {key: a[key] for key in FIELDS.split(",")}
    require(type(row["objectid"]) is int and row["asset_status"] in ("Removed", "In Use"), "Invalid meter status or ID")
    for field in ("road_id", "parking_type", "days_of_operation", "side"):
        require(isinstance(row[field], str) and row[field].strip(), f"Missing {field}")
    require(row["carpark_name"] is None or isinstance(row["carpark_name"], str), "Invalid car park")
    require(row["public_hol_free"] in ("True", "False"), "Unknown holiday flag")
    for field in ("tariff", "max_stay_hours", "max_stay_minutes"):
        require(type(row[field]) in (float, int) and 0 < row[field] < 100000, f"Invalid {field}")
    if row["chgd_on"] is not None:
        datetime.fromisoformat(row["chgd_on"])
    edit = instant(row.pop("EditDate"))
    require(edit <= edited, "Meter changed during request")
    row["edited_utc"] = edit.isoformat().replace("+00:00", "Z")
    time = r"(?:[01]\d|2[0-3]):[0-5]\d"
    hours = row["hours_of_operation"]
    require(re.fullmatch(time + " to " + time, hours), "Unrecognised operating hours")
    if hours[:5] == hours[-5:]:
        row["warning"] = "Identical start and end times. Operating period unknown."
    point = feature["geometry"]
    x, y = point["x"], point["y"]
    require(166 < x < 171 and -46 < y < -43, "Unexpected meter coordinates")
    return dict(row, longitude=x, latitude=y)


def lookup(args):
    layer = fetch(ROOT + "?f=json")
    require([f["alias"] for f in layer["fields"] if f["name"] == "tariff"] == ["Tariff per hour"],
            "Hourly unit missing or changed")
    edited = instant(layer["editingInfo"]["dataLastEditDate"])
    age = datetime.now(timezone.utc) - edited
    require(timedelta(minutes=-5) <= age <= timedelta(days=120), "Stale or future layer edit")
    ids = fetch(IDS)["objectIds"]
    require(isinstance(ids, list) and ids and all(type(i) is int for i in ids) and len(ids) == len(set(ids)),
            "Empty or invalid inventory")
    data = fetch(SOURCE)
    require(data["spatialReference"]["wkid"] == 4326, "Expected WGS84")
    rows = [meter(f, edited) for f in data["features"]]
    require(len(ids) == len(rows) and set(ids) == {r["objectid"] for r in rows}, "Incomplete meter set")
    active = [r for r in rows if r["asset_status"] == "In Use"]
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    q = (args.query or "").strip().casefold()
    selected = [r for r in active if west <= r["longitude"] <= east and south <= r["latitude"] <= north
                and any(q in (r[k] or "").casefold() for k in ("road_id", "carpark_name"))]
    if not selected:
        raise Invalid("No matching in-use meter. Check the road, car park name or box. Parking unknown.")
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0", latest_data=edited.isoformat().replace("+00:00", "Z"))
    meta.update(layer_url=ROOT, ids_url=IDS, time_zone="Pacific/Auckland", tariff_unit="NZD per hour",
                total=len(rows), removed=len(rows) - len(active), returned=len(selected), paging_complete=True,
                notice=NOTE)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="road or car park name fragment")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(ROOT, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not args.query.strip():
            raise Invalid("Give a non-empty road or car park name")
        return lookup(args)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify parking meters: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | CC BY 4.0 | layer edited {m['latest_data']} | retrieved {m['retrieved_at']}")
        print(SOURCE)
        print(f"{m['returned']}/{m['total']} meters, {m['removed']} removed | Pacific/Auckland | {NOTE}")
        for r in data["results"]:
            print(f"#{r['objectid']} {r['road_id']} | {r['carpark_name'] or 'unnamed'} | {r['parking_type']} | "
                  f"{r['longitude']}, {r['latitude']} | edited {r['edited_utc']}")
            print(f"NZD {r['tariff']}/hour | {r['days_of_operation']} {r['hours_of_operation']} | "
                  f"max {r['max_stay_minutes']} minutes ({r['max_stay_hours']} hours) | "
                  f"public holidays free: {r['public_hol_free']}", r.get("warning", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
