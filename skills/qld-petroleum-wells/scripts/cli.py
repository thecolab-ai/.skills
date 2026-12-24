#!/usr/bin/env python3
"""Read Queensland coal seam gas and petroleum well records."""
import argparse
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "spatial-gis.information.qld.gov.au"
ROOT = f"https://{HOST}/arcgis/rest/services/GeoscientificInformation/Boreholes/MapServer"
OWNER = "Queensland Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development"
LICENCE = "© State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026. CC BY 4.0."
FIELDS = ("objectid,bore_no,bore_name,bore_type,bore_subtype,status,result,rig_release_date,"
          "total_depth_driller,total_depth_logger,operator_name")
WARNING = ("Mapped wells include proposals. Layer update time and present production unknown. "
           "Rig release dates use AEST. Locations are approximate.")
PAGE = 100


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(layer, params):
    url = f"{ROOT}/{layer}/query?" + urlencode(params)
    data = nzfetch.fetch_json(url, timeout=18, max_bytes=8_000_000, allowed_hosts={HOST})
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError(f"ArcGIS error or truncated layer {layer}")
    return data


def identifiers(layer, params):
    data = fetch(layer, dict(params, f="json", returnIdsOnly="true"))
    if data.get("objectIdFieldName") != "objectid" or "objectIds" not in data:
        raise ValueError("Missing well object IDs")
    ids = data["objectIds"]
    if ids is None:
        return []
    if not isinstance(ids, list) or not all(type(k) is int for k in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid or repeated well object ID")
    return sorted(ids)


def point(geometry):
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        return None
    xy = geometry.get("coordinates")
    if (isinstance(xy, list) and len(xy) == 2 and all(type(v) in (float, int) for v in xy)
            and 130 < xy[0] < 160 and -32 < xy[1] < -7):
        return dict(type="Point", coordinates=xy)
    return None


def record(attrs, kind, number, geometry, today):
    well = attrs.get("bore_no")
    if (type(well) is not int or well < 1 or (number and number != well)
            or attrs.get("bore_type") != kind):
        raise ValueError("Unmatched well ID or type")
    row = dict(well=well, bore_type=kind, objectid=attrs["objectid"], geometry=point(geometry))
    unknown = [] if row["geometry"] else ["geometry"]
    for field in ("bore_name", "bore_subtype", "status", "result", "operator_name"):
        value = attrs.get(field)
        clean = value.strip() if isinstance(value, str) and "\ufffd" not in value else None
        row[field] = clean or None
        if not clean and (field in ("bore_name", "status") or field not in attrs or value is not None):
            unknown.append(field)
    for field in ("total_depth_driller", "total_depth_logger"):
        value = attrs.get(field)
        if type(value) in (int, float) and math.isfinite(value) and value >= 0:
            row[field + "_m"] = value
        else:
            row[field + "_m"] = None
            if value is not None or field not in attrs:
                unknown.append(field + "_m")
    epoch = attrs.get("rig_release_date")
    release = None
    if type(epoch) is int:
        try:
            day = datetime.fromtimestamp(epoch / 1000, timezone(timedelta(hours=10))).date()
            if day <= today:
                release = day.isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    if not release and (epoch is not None or "rig_release_date" not in attrs):
        unknown.append("rig_release_date")
    return dict(row, rig_release_date=release, unknown=unknown)


def query(args):
    params = {"where": "1=1"}
    if args.well is not None:
        match = re.fullmatch(r"(?:BH\s*)?([0-9]{1,8})", args.well.strip(), re.I)
        if not match or not int(match[1]):
            raise Invalid("Supply a well number")
        args.well = int(match[1])
        params["where"] = f"bore_no={args.well}"
    if args.bbox:
        params.update(geometry=",".join(map(str, args.bbox)), geometryType="esriGeometryEnvelope",
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    if not args.well and not args.bbox:
        raise Invalid("Supply --well or --bbox")
    today = datetime.now(timezone(timedelta(hours=10))).date()
    records, skipped, total = [], [], 0
    for layer, kind in ((1, "COAL SEAM GAS"), (8, "PETROLEUM")):
        ids = identifiers(layer, params)
        total += len(ids)
        if total > 200:
            raise Invalid("Over 200 matching wells. Narrow the map box")
        for offset in range(0, len(ids), PAGE):
            subset = ids[offset:offset+PAGE]
            page = fetch(layer, dict(params, f="geojson", objectIds=",".join(map(str, subset)),
                                     outFields=FIELDS, outSR=4326))
            features = page.get("features")
            if page.get("type") != "FeatureCollection" or not isinstance(features, list):
                raise ValueError("Missing well features")
            seen = set()
            for item in features:
                attrs = item.get("properties") if isinstance(item, dict) else None
                if not isinstance(attrs, dict) or type(attrs.get("objectid")) is not int:
                    raise ValueError("Missing well identifier")
                key = attrs["objectid"]
                if key not in subset or key in seen:
                    raise ValueError("Unexpected or duplicate well")
                seen.add(key)
                try:
                    records.append(record(attrs, kind, args.well, item.get("geometry"), today))
                except ValueError as exc:
                    skipped.append(dict(layer=layer, objectid=key, well=attrs.get("bore_no"), reason=str(exc)))
            if len(seen) != len(subset):
                raise ValueError("Incomplete map page")
    if not total:
        raise Invalid("No matching Queensland coal seam gas or petroleum wells")
    if not records:
        raise ValueError("No verifiable well records")
    latest = max((r["rig_release_date"] for r in records if r["rig_release_date"]), default=None)
    meta = provenance(ROOT, OWNER, licence=LICENCE, latest_data=latest)
    meta.update(total=total, returned=len(records), skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped or any(r["unknown"] for r in records)), paging_complete=True,
                warning=WARNING)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", geometry=r.pop("geometry"), properties=r)
                                 for r in records], meta)
    return result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--well", help="Exact well number")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)

    def fail(code, message, retry=None):
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(ROOT, OWNER, licence=LICENCE), retry_after=retry)))
        else:
            print(f"qld-petroleum-wells: {message} ({ROOT})", file=sys.stderr)
        return code

    try:
        data = query(parser.parse_args(argv))
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Cannot verify well map: {exc}")
    if machine:
        print(json.dumps(data))
    else:
        meta = data["meta"]
        print("Queensland wells | {returned} of {total} | paging complete".format(**meta))
        print(WARNING)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(("{well} {bore_name} | {bore_type} | {bore_subtype} | {operator_name} | {status} | "
                   "result {result} | driller {total_depth_driller_m} m | logger {total_depth_logger_m} m | "
                   "rig release {rig_release_date}").format(
                       **{k: v if v is not None else "unknown" for k, v in row.items()}))
            if row["geometry"]:
                print("  Longitude, latitude", *row["geometry"]["coordinates"])
            if row["unknown"]:
                print("  Unknown:", ", ".join(row["unknown"]))
        print(LICENCE)
        print("Retrieved", meta["retrieved_at"], ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
