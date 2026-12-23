#!/usr/bin/env python3
"""Find Queensland monitoring bores or read the latest water measurements per pipe."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import io
import json
import re
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import (error_envelope, geojson_envelope, parse_bbox, provenance,
                        result_envelope)

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/InlandWaters/GroundAndSurfaceWaterMonitoring/MapServer/3"
PUBLISHER = "State of Queensland"
LICENCE = "State of Queensland copyright. Check reuse rights before redistribution."
REPORT = "https://resources.information.qld.gov.au/groundwater/reports/waterleveldata?rn="
AEST = timezone(timedelta(hours=10))
SIZE = 20
FIELDS = "objectid,rn_char,facility_status_decode,facility_type_decode,drilled_date,water_level_data_url"
HEADER = ("RN,Pipe,Date Recorded,Time,Measurement(m),Measuring Point,ElevationMeas(m),Remark,"
          "Measurement Type,Quality Code,Collection Authority,Private Collector,Project Code,"
          "Collection Method,Data Input From,").split(",")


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


def bore(feature, bbox):
    if not isinstance(feature, dict) or not isinstance(feature.get("attributes"), dict):
        raise ValueError("Missing bore attributes")
    a = feature["attributes"]
    rn = a.get("rn_char")
    if (not isinstance(rn, str) or not re.fullmatch(r"[0-9]{1,10}", rn)
            or a.get("water_level_data_url") != REPORT + rn or type(a.get("objectid")) is not int):
        raise ValueError("Unexpected bore number, ID or report link")
    if not all(isinstance(a.get(key), str) and a[key].strip()
               for key in ("facility_status_decode", "facility_type_decode")):
        raise ValueError("Missing bore status or type")
    point = feature.get("geometry")
    if (not isinstance(point, dict) or any(type(point.get(k)) not in (int, float) for k in ("x", "y"))
            or not bbox[0] <= point["x"] <= bbox[2] or not bbox[1] <= point["y"] <= bbox[3]):
        raise ValueError("Invalid bore point or point outside requested bounds")
    if "drilled_date" not in a:
        raise ValueError("Missing drilling date column")
    drilled = a["drilled_date"]
    if drilled is not None:
        if type(drilled) is not int or not -6_000_000_000_000 <= drilled <= 6_000_000_000_000:
            raise ValueError("Invalid drilling date")
        drilled = datetime.fromtimestamp(drilled / 1000, timezone.utc).date().isoformat()
    return dict(rn=rn, facility_status=a["facility_status_decode"], facility_type=a["facility_type_decode"],
                drilled_date=drilled, longitude=point["x"], latitude=point["y"], report_url=REPORT + rn)


def find(bbox, page, geojson):
    if page < 1:
        raise InputError("Page numbers start at 1")
    area = dict(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope",
                spatialRel="esriSpatialRelIntersects", inSR=4326)
    _, count = query(dict(area, returnCountOnly="true"))
    total = count.get("count")
    if type(total) is not int or total < 0:
        raise ValueError("Missing bore count")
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
    identities = []
    for feature in features:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        attrs = attrs if isinstance(attrs, dict) else {}
        rn, oid = attrs.get("rn_char"), attrs.get("objectid")
        identities.append((rn if isinstance(rn, str) and re.fullmatch(r"[0-9]{1,10}", rn) else None,
                           oid if type(oid) is int else None))
    numbers = Counter(rn for rn, _ in identities)
    objects = Counter(oid for _, oid in identities)
    rows, ids, skipped = [], [], []
    for pos, (feature, (rn, oid)) in enumerate(zip(features, identities), 1):
        try:
            if (rn is not None and numbers[rn] > 1) or (oid is not None and objects[oid] > 1):
                raise ValueError("Duplicate bore number or object ID")
            rows.append(bore(feature, bbox))
            ids.append(oid)
        except ValueError as exc:
            skipped.append(dict(position=pos, rn=rn, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable bores on page")
    if ids != sorted(ids):
        raise ValueError("Unexpected bore order")
    meta = metadata(url)
    meta.update(skipped=skipped, skipped_count=len(skipped))
    meta.update(total=total, page=page, next_page=page + 1 if more else None, returned=len(rows),
                paging_complete=not more, partial=total > len(rows), bbox=bbox,
                note="Government monitoring layer only. Layer update date unknown. Drilling dates are not reading dates.")
    if geojson:
        points = []
        for row in rows:
            xy = [row.pop("longitude"), row.pop("latitude")]
            points.append(dict(type="Feature", geometry=dict(type="Point", coordinates=xy), properties=row))
        return geojson_envelope(points, meta)
    return result_envelope(rows, meta)


def metres(text):
    if text in ("", "N/A"):
        return None
    if not re.fullmatch(r"[+-]?[0-9]{1,7}(?:\.[0-9]{1,10})?", text):
        raise ValueError("Unexpected metre value")
    return float(text)


def read_levels(text, rn, today, skipped=None):
    if "<title>request rejected</title>" in text[:500].casefold():
        raise nzfetch.Blocked("Queensland rejected the report request. Check the bore number and access.")
    if not text.endswith("\n"):
        raise ValueError("Incomplete groundwater report")
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Expected the Queensland water level CSV header")
    if skipped is None:
        skipped = []
    latest, days, undated = {}, {}, set()
    count = 0
    for count, row in enumerate(reader, 1):
        raw_pipe = row[1].strip() if len(row) > 1 else ""
        pipe = raw_pipe if re.fullmatch(r"[A-Z0-9]{1,4}", raw_pipe) else None
        if not pipe or row[0].strip() != rn:
            skipped.append(dict(record=count, pipe=pipe, reason="Invalid pipe or wrong bore number"))
            continue
        try:
            day = datetime.strptime(row[2], "%d/%m/%Y").date()
            if day > today:
                raise ValueError
        except (ValueError, IndexError):
            undated.add(pipe)
            skipped.append(dict(record=count, pipe=pipe, reason="Unknown or future date, pipe withheld"))
            continue

        # Advance the date even if the value is broken. Never promote an older row.
        if pipe not in days or day > days[pipe]:
            days[pipe], latest[pipe] = day, []
        try:
            if (len(row) != len(HEADER) or row[-1] or any("\ufffd" in value for value in row)
                    or (row[3] and not re.fullmatch(r"(?:[01][0-9]|2[0-3])[0-5][0-9]", row[3]))):
                raise ValueError("Malformed reading")
            entry = dict(rn=rn, pipe=pipe, recorded=day.isoformat(), time_hhmm=row[3] or None,
                         measurement_m=metres(row[4]), measuring_point=row[5] or None,
                         elevation_meas_m=metres(row[6]), has_remark=bool(row[7]),
                         measurement_type=row[8] or None, quality_code=row[9] or None,
                         collection_method=row[13] or None, over_180_days_old=(today - day).days > 180)
        except ValueError as exc:
            skipped.append(dict(record=count, pipe=pipe, recorded=day.isoformat(), reason=str(exc)))
            continue
        if day == days[pipe]:
            latest[pipe].append(entry)
    results = [item for key in sorted(latest) if key not in undated for item in latest[key]]
    if not results:
        raise ValueError("No verifiable latest observations. Check the bore number and report.")
    return count, results


def levels(rn):
    if not re.fullmatch(r"[0-9]{1,10}", rn):
        raise InputError("Supply the numeric bore number without RN")
    url = REPORT + rn
    text = nzfetch.fetch_text(url, allowed_hosts={"resources.information.qld.gov.au"},
                              timeout=20, max_bytes=2_000_000)
    skipped = []
    count, results = read_levels(text, rn, local_date(), skipped)
    meta = metadata(url)
    meta.update(latest_data=max(r["recorded"] for r in results), records_scanned=count, returned=len(results),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                paging_complete=True, note="Last recorded day per identified pipe. Signed source values in metres. "
                "Time zone and current level unknown. Check the report for remarks. Null means missing.")
    return result_envelope(results, meta)


def show_metres(value):
    return "unknown" if value is None else f"{value} m"


def display(data):
    meta = data["meta"]
    print(f"{PUBLISHER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(meta["note"])
    if meta["skipped_count"]:
        print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
    if "page" in meta:
        print(f"Page {meta['page']} | {meta['returned']}/{meta['total']} bores | next {meta['next_page'] or 'none'}")
        for r in data["results"]:
            print(f"RN {r['rn']} | {r['facility_type']} | {r['facility_status']} | drilled {r['drilled_date'] or 'unknown'} "
                  f"| {r['longitude']}, {r['latitude']} WGS84 | {r['report_url']}")
    else:
        print(f"{meta['returned']} records from {meta['records_scanned']} observations")
        for r in data["results"]:
            age = " (over 180 days old)" if r["over_180_days_old"] else ""
            remark = " | see source remark" if r["has_remark"] else ""
            print(f"RN {r['rn']} pipe {r['pipe']} | {r['recorded']} {r['time_hhmm'] or ''}{age}")
            print(f"  Measurement {show_metres(r['measurement_m'])} | {r['measuring_point'] or 'unknown'} | "
                  f"ElevationMeas {show_metres(r['elevation_meas_m'])} | {r['measurement_type'] or 'unknown'} | "
                  f"quality {r['quality_code'] or 'unknown'} | {r['collection_method'] or 'unknown'}{remark}")
    print(LICENCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    area = commands.add_parser("bores", help="read one map page", allow_abbrev=False)
    area.add_argument("--bbox", required=True, type=parse_bbox, help="minLon,minLat,maxLon,maxLat WGS84")
    area.add_argument("--page", type=int, default=1)
    area.add_argument("--format", choices=["json", "geojson"])
    report = commands.add_parser("levels", help="latest records per pipe", allow_abbrev=False)
    report.add_argument("rn", help="numeric registered bore number")
    for command in (area, report):
        command.add_argument("--json", action="store_true")
    machine = "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv)
    try:
        args = parser.parse_args(argv)
        data = levels(args.rn) if args.command == "levels" else find(args.bbox, args.page, args.format == "geojson")
    except (nzfetch.FetchError, ValueError, csv.Error) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if machine:
            print(json.dumps(error_envelope(code, str(exc), metadata(SOURCE_URL),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            message = nzfetch.error_text(exc) if isinstance(exc, nzfetch.FetchError) else str(exc)
            print(f"Queensland groundwater: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(data))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
