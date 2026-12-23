#!/usr/bin/env python3
"""Read Queensland production mining lease permit polygons."""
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
ROOT = f"https://{HOST}/arcgis/rest/services/Economy/MinesPermitsCurrent/MapServer"
OWNER = "Queensland Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development"
LICENCE = "© State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026. CC BY 4.0."
FIELDS = ("objectid,permitnumber,displayname,permitstatus,permitstate,lodgedate,approvedate,"
          "expirydate,permitminerals,shapeareahectares")
WARNING = ("Queensland production ML permit map only. No layer update date supplied. "
           "Legal currency, access and surface rights unknown. Areas cover entire permits.")
PAGE = 50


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
        raise ValueError("Missing permit IDs")
    ids = data["objectIds"]
    if ids is None:
        return []
    if not isinstance(ids, list) or not all(type(k) is int for k in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid or repeated permit ID")
    return sorted(ids)


def valid_polygon(polygon):
    if not isinstance(polygon, list) or not polygon:
        return False
    for ring in polygon:
        if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
            return False
        for p in ring:
            if (not isinstance(p, list) or len(p) != 2 or not all(type(v) in (float, int) for v in p)
                    or not (130 < p[0] < 160 and -32 < p[1] < -7)):
                return False
    return True


def day(value):
    if type(value) is int:
        try:
            return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).date().isoformat()
        except OverflowError:
            pass
    return None


def record(attrs, status, number, today):
    ml = attrs.get("permitnumber")
    if (type(ml) is not int or ml <= 0 or attrs.get("displayname") != f"ML {ml}"
            or attrs.get("permitstatus") != status or number and number != ml):
        raise ValueError("Unmatched ML number or status")
    dates, unknown = {}, []
    for field in ("lodgedate", "approvedate", "expirydate"):
        value = attrs.get(field)
        dates[field] = day(value)
        if dates[field] is None and (status == "Granted" or field == "lodgedate" or value is not None):
            unknown.append(field)
    area = attrs.get("shapeareahectares")
    if type(area) not in (int, float) or not math.isfinite(area) or area < 0:
        area = None
        unknown.append("area_ha")
    for field in ("permitminerals", "permitstate"):
        value = attrs.get(field)
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            if field == "permitstate" or field not in attrs or value not in (None, ""):
                unknown.append(field)
            attrs[field] = None
    if not any(dates.values()):
        raise ValueError("No verifiable permit dates")
    expiry = dates["expirydate"]
    return dict(ml=ml, objectid=attrs["objectid"], permit_status=status, permit_state=attrs["permitstate"],
                minerals=attrs["permitminerals"], area_ha=area, **dates, unknown=unknown,
                expiry_date_passed=expiry < today if expiry else None)


def query(args):
    params = {"where": "1=1"}
    if args.ml is not None:
        match = re.fullmatch(r"(?:ML\s*)?([0-9]{1,8})", args.ml.strip(), re.I)
        if not match or not int(match[1]):
            raise Invalid("Supply an ML number")
        args.ml = int(match[1])
        params["where"] = f"permitnumber={args.ml}"
    if args.bbox:
        params.update(geometry=",".join(map(str, args.bbox)), geometryType="esriGeometryEnvelope",
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    if not args.ml and not args.bbox:
        raise Invalid("Supply --ml or --bbox")
    today = datetime.now(timezone(timedelta(hours=10))).date().isoformat()
    records, skipped, total = [], [], 0
    for layer, status in ((40, "Application"), (44, "Granted")):
        ids = identifiers(layer, params)
        total += len(ids)
        if total > 200:
            raise Invalid("Over 200 matching polygons. Narrow the map box")
        for offset in range(0, len(ids), PAGE):
            subset = ids[offset:offset+PAGE]
            page = fetch(layer, dict(params, f="geojson", objectIds=",".join(map(str, subset)),
                                     outFields=FIELDS, outSR=4326))
            features = page.get("features")
            if page.get("type") != "FeatureCollection" or not isinstance(features, list):
                raise ValueError("Missing permit features")
            seen = set()
            for item in features:
                attrs = item.get("properties") if isinstance(item, dict) else None
                if not isinstance(attrs, dict) or type(attrs.get("objectid")) is not int:
                    raise ValueError("Missing polygon identifier")
                key = attrs["objectid"]
                if key not in subset or key in seen:
                    raise ValueError("Unexpected or duplicate polygon")
                seen.add(key)
                try:
                    row = record(attrs, status, args.ml, today)
                except ValueError as exc:
                    skipped.append(dict(layer=layer, objectid=key, ml=attrs.get("displayname"), reason=str(exc)))
                    continue
                geometry = item.get("geometry")
                if isinstance(geometry, dict) and geometry.get("type") in ("Polygon", "MultiPolygon"):
                    polys = geometry.get("coordinates")
                    if geometry["type"] == "Polygon":
                        polys = [polys]
                    if isinstance(polys, list) and polys and all(valid_polygon(p) for p in polys):
                        records.append(dict(row, geometry=geometry))
                        continue
                row["unknown"].append("geometry")
                records.append(dict(row, geometry=None))
            if len(seen) != len(subset):
                raise ValueError("Incomplete map page")
    if not total:
        raise Invalid("No matching ML permit polygons. Rights unknown")
    if not records:
        raise ValueError("No verifiable mining leases")
    latest = max((r[k] for r in records for k in ("lodgedate", "approvedate") if r[k]), default=None)
    meta = provenance(ROOT, OWNER, licence=LICENCE, latest_data=latest)
    meta.update(total=total, returned=len(records), skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped or any(r["unknown"] for r in records)), paging_complete=True,
                warning=WARNING, expiry_checked_aest=today)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", geometry=r.pop("geometry"), properties=r)
                                 for r in records], meta)
    return result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ml", help="Exact ML number")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)

    def fail(code, message, retry=None):
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(ROOT, OWNER, licence=LICENCE), retry_after=retry)))
        else:
            print(f"qld-mining-leases: {message} ({ROOT})", file=sys.stderr)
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
        return fail(6, f"Cannot verify mining lease map: {exc}")
    if machine:
        print(json.dumps(data))
    else:
        meta = data["meta"]
        print("Queensland ML permit polygons | {returned} of {total} | expiry checked {expiry_checked_aest} AEST".format(**meta))
        print(WARNING)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(("ML {ml} | {permit_status} | state {permit_state} | {area_ha} ha | minerals {minerals} | "
                   "lodged {lodgedate} | approved {approvedate} | expiry {expirydate}").format(
                       **{k: v if v is not None else "unknown" for k, v in row.items()}))
            if row["unknown"]:
                print("  Unknown:", ", ".join(row["unknown"]))
            if row["expiry_date_passed"]:
                print("  Published expiry date has passed")
        print(LICENCE)
        print("Retrieved", meta["retrieved_at"], ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
