#!/usr/bin/env python3
"""Find historical soil surface carbon observations in a Queensland map box."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import (error_envelope, geojson_envelope, parse_bbox, provenance,
                        result_envelope)

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE_URL = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/SoilsAndLandResource/MapServer/105"
PUBLISHER = "State of Queensland"
LICENCE = "© The State of Queensland 2025, CC BY 4.0"
AEST = timezone(timedelta(hours=10))
SIZE = 20
FIELDS = ("objectid,project_code,site_id,obs_no,obs_date,oc_value,oc_method,surf_up_depth,"
          "surf_lw_depth,asc_ord,asc_subord,surf_texture,surf_clay,land_use,disturbance,bulk_sample")
PERCENT = {"6A1 OC - Walkley/Black", "6B1 Total OC - Heanes", "6B4 Total C, Leco furnace", "6Z Carbon"}
NOTE = ("Historical site observations only. Layer update date unknown. Methods differ. "
        "Only use % where identified by method. Other carbon units are unknown. "
        "No inference of current soil condition, carbon stocks or credits.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def metadata(url):
    return provenance(url, PUBLISHER, licence=LICENCE)


def local_date():
    return datetime.now(AEST).date()


def query(params):
    url = SOURCE_URL + "/query?" + urlencode(dict(f="json", **params))
    data = nzfetch.fetch_json(url, allowed_hosts={"spatial-gis.information.qld.gov.au"},
                              timeout=15, max_bytes=200_000)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("Queensland map service returned an error")
    return url, data


def numeric(value):
    return type(value) in (float, int) and math.isfinite(value)


def observation(feature, bbox):
    if not isinstance(feature, dict) or not isinstance(feature.get("attributes"), dict):
        raise ValueError("Missing site attributes")
    a = feature["attributes"]
    if set(a) != set(FIELDS.split(",")):
        raise ValueError("Missing or changed soil fields")
    if any(type(a[k]) is not int for k in ("objectid", "site_id", "obs_no")):
        raise ValueError("Invalid site or observation ID")
    for key in ("project_code", "oc_method", "asc_ord", "asc_subord", "surf_texture",
                "land_use", "disturbance", "bulk_sample"):
        if (key in ("project_code", "oc_method") or a[key] is not None) and (
                not isinstance(a[key], str) or not a[key].strip()):
            raise ValueError(f"Missing or changed {key}")
    coord = feature.get("geometry")
    if (not isinstance(coord, dict) or not all(numeric(coord.get(k)) for k in ("x", "y"))
            or not bbox[0] <= coord["x"] <= bbox[2] or not bbox[1] <= coord["y"] <= bbox[3]):
        raise ValueError("Invalid observation location")
    stamp = a["obs_date"]
    if type(stamp) is not int or not -6_000_000_000_000 <= stamp <= 6_000_000_000_000:
        raise ValueError("Invalid observation date")
    day = datetime.fromtimestamp(stamp / 1000, timezone.utc).date()
    if day > local_date():
        raise ValueError("Future observation")
    upper, lower = a["surf_up_depth"], a["surf_lw_depth"]
    clay = a["surf_clay"]
    if (not numeric(a["oc_value"]) or a["oc_value"] < 0
            or not numeric(upper) or not numeric(lower) or not 0 <= upper < lower
            or clay is not None and (not numeric(clay) or not 0 <= clay <= 100)):
        raise ValueError("Invalid surface measurement or interval")
    return dict(project_code=a["project_code"], site_id=a["site_id"], obs_no=a["obs_no"],
                observed=day.isoformat(), longitude=coord["x"], latitude=coord["y"],
                carbon_value=a["oc_value"], carbon_unit="%" if a["oc_method"] in PERCENT else None,
                method=a["oc_method"], top_m=upper, bottom_m=lower, bulk_sample=a["bulk_sample"],
                soil_order=a["asc_ord"], suborder=a["asc_subord"], texture=a["surf_texture"],
                clay_percent=clay, land_use=a["land_use"], disturbance=a["disturbance"])


def find(bbox, page, geojson):
    if page < 1:
        raise InputError("Page numbers start at 1")
    area = dict(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326)
    _, count = query(dict(area, returnCountOnly="true"))
    total = count.get("count")
    if type(total) is not int or total < 0:
        raise ValueError("Missing observation count")
    offset = (page - 1) * SIZE
    if not total or offset >= total:
        raise InputError(f"No records on this page ({total} mapped). Check --bbox or --page.")
    url, data = query(dict(area, outSR=4326, returnGeometry="true", outFields=FIELDS,
                           orderByFields="objectid", resultOffset=offset, resultRecordCount=SIZE))
    features = data.get("features")
    more = offset + SIZE < total
    if (not isinstance(features, list) or len(features) != min(SIZE, total - offset)
            or data.get("exceededTransferLimit", False) is not more
            or data.get("geometryType") != "esriGeometryPoint"
            or not isinstance(data.get("spatialReference"), dict) or data["spatialReference"].get("wkid") != 4326):
        raise ValueError("Incomplete map page or unexpected spatial reference")
    rows = [observation(f, bbox) for f in features]
    ids = [f["attributes"]["objectid"] for f in features]
    if ids != sorted(set(ids)) or len({(r["project_code"], r["site_id"], r["obs_no"]) for r in rows}) != len(rows):
        raise ValueError("Unexpected order or duplicate observation")
    meta = metadata(url)
    meta.update(total=total, page=page, next_page=page + 1 if more else None, returned=len(rows),
                paging_complete=not more, bbox=bbox, note=NOTE,
                unknown_carbon_units=sum(r["carbon_unit"] is None for r in rows))
    if geojson:
        points = []
        for row in rows:
            xy = [row.pop("longitude"), row.pop("latitude")]
            points.append(dict(type="Feature", geometry=dict(type="Point", coordinates=xy), properties=row))
        return geojson_envelope(points, meta)
    return result_envelope(rows, meta)


def display(data):
    m = data["meta"]
    print(LICENCE, m["source_url"], "retrieved", m["retrieved_at"])
    print(m["returned"], "of", m["total"], "observations, page", m["page"], "next", m["next_page"] or "none")
    print(NOTE)
    for r in data["results"]:
        print(r["project_code"], r["site_id"], "obs", r["obs_no"], r["observed"],
              "WGS84", r["longitude"], r["latitude"])
        print(r["method"], r["carbon_value"], r["carbon_unit"] or "(unit unknown)",
              f'| {r["top_m"]}–{r["bottom_m"]} m |', r["soil_order"] or "unknown", r["texture"] or "unknown",
              "| clay", r["clay_percent"] if r["clay_percent"] is not None else "unknown", "%",
              "|", r["land_use"] or "unknown")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--bbox", required=True, type=parse_bbox, help="minLon,minLat,maxLon,maxLat WGS84")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--format", choices=["json", "geojson"])
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv)
    try:
        args = parser.parse_args(argv)
        data = find(args.bbox, args.page, args.format == "geojson")
    except (nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if machine:
            print(json.dumps(error_envelope(code, str(exc), metadata(SOURCE_URL),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            message = nzfetch.error_text(exc) if isinstance(exc, nzfetch.FetchError) else str(exc)
            print(f"Queensland soil carbon: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(data))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
