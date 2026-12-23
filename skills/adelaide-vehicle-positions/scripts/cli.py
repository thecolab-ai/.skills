#!/usr/bin/env python3
"""Read vehicle positions and occupancy labels from Adelaide Metro GTFS Realtime."""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, geojson_envelope, error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
HOST = "gtfs.adelaidemetro.com.au"
URL = "https://gtfs.adelaidemetro.com.au/v1/realtime/vehicle_positions/debug"
ZONE = "Australia/Adelaide"
MAX_AGE = 90
NOTE = ("Partial coverage. Only reports up to 90 seconds old within the region. "
        "Occupancy may change or be unknown. No boarding or seat guarantee.")

# Match complete messages, including optional equipment fields that are
# not used to infer vehicle accessibility.
HEADER = re.compile(r'header { gtfs_realtime_version: "1.0" incrementality: FULL_DATASET timestamp: (\d+) }')
REPORT = re.compile(
    r'id: "([^"]+)" vehicle { trip { trip_id: "([^"]+)" start_date: "(\d{8})" '
    r'schedule_relationship: SCHEDULED route_id: "([^"]+)" direction_id: ([01]) } '
    r'position { latitude: ([-.\d]+) longitude: ([-.\d]+) '
    r'(?:bearing: [-.\d]+ )?(?:speed: [-.\d]+ )?} timestamp: (\d+) '
    r'vehicle { id: "([^"]+)" (?:label: "[^"]*" )?'
    r'(?:\[transit_realtime\.tfnsw_vehicle_descriptor\] { '
    r'(?:air_conditioned: (?:true|false) )?(?:wheelchair_accessible: \d+ )?} )?'
    r'} (?:occupancy_status: ([A-Z_]+) )?} }')


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(text, args, now, meta):
    zone = ZoneInfo(ZONE)
    header, *entities = " ".join(text.split()).split(" entity { ")
    match = HEADER.fullmatch(header)
    if not match:
        raise ValueError("Missing or changed full feed")
    created = int(match[1])
    stamp = datetime.fromtimestamp(created, zone)
    meta.update(latest_data=stamp.isoformat(), timezone=ZONE, feed_age_seconds=now-created)
    if not 0 <= now-created <= MAX_AGE:
        raise ValueError("Stale or future feed timestamp. Positions unknown")
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    if entities:
        # A cut-off download is different from a complete but unfamiliar record.
        tail = re.sub(r'"[^"]*"', '', entities[-1])
        if not tail.endswith("}") or tail.count("}") != tail.count("{") + 1:
            raise ValueError("Incomplete final vehicle message")
    ids = set()
    skipped = []
    rows = []
    stale = outside = 0
    for index, block in enumerate(entities, 1):
        report = REPORT.fullmatch(block)
        if not report:
            entity_id = re.match(r'id: "([^"]+)"', block)
            skipped.append(entity_id[1] if entity_id else f"#{index}")
            continue
        key, trip, start, route, direction, lat, lon, measured, vehicle, occupancy = report.groups()
        try:
            updated = int(measured)
            lat, lon = float(lat), float(lon)
            service = datetime.strptime(start, "%Y%m%d").date()
        except ValueError:
            skipped.append(key)
            continue
        if key in ids or updated > created or abs((service - stamp.date()).days) > 1:
            skipped.append(key)
            continue
        ids.add(key)
        if now - updated > MAX_AGE:
            stale += 1
            continue
        # The feed includes placeholder coordinates at (0, 0).
        if not (137 <= lon <= 140 and -36 <= lat <= -34):
            outside += 1
            continue
        if not (west <= lon <= east and south <= lat <= north):
            continue
        if args.route and args.route.casefold() != route.casefold():
            continue
        if args.trip_id and args.trip_id != trip:
            continue
        rows.append(dict(vehicle_id=vehicle, route_id=route, direction_id=int(direction), trip_id=trip,
                         service_date=str(service), latitude=lat, longitude=lon, occupancy_status=occupancy,
                         measured_at=datetime.fromtimestamp(updated, zone).isoformat(), age_seconds=now-updated))
    meta.update(total=len(entities), skipped_count=len(skipped), skipped_ids=skipped,
                stale_excluded=stale, outside_region_excluded=outside,
                returned=len(rows), paging_complete=True, partial=True, warning=NOTE)
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} vehicle reports ({', '.join(skipped)})."
        if not ids:
            raise ValueError("No readable vehicle reports in non-empty feed")
    if not entities:
        meta["warning"] += " The feed reported no vehicles. Service and filter validity are unknown."
    elif not rows:
        meta["warning"] += " No matching recent vehicle reports. Position, service and filter validity are unknown."
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--trip-id", type=str.strip, help="exact GTFS trip ID")
    parser.add_argument("--route", type=str.strip, help="exact route ID")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
    try:
        args = parser.parse_args(argv)
        if args.trip_id == "" or args.route == "" or not (args.trip_id or args.route or args.bbox):
            raise InputError("Provide --trip-id, --route or --bbox")
        text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=12_000_000)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        return parse(text, args, int(time.time()), meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Adelaide time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify Adelaide vehicle reports: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {URL}")
        print("Feed {latest_data} | {returned} of {total} reports | excluded {stale_excluded} stale "
              "and {outside_region_excluded} outside region".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print("{measured_at} | {age_seconds}s | route {route_id} direction {direction_id} | trip {trip_id} "
                  "service {service_date} | vehicle {vehicle_id} | lat {latitude} lon {longitude}".format(**row),
                  "| occupancy", row["occupancy_status"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
