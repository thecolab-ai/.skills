#!/usr/bin/env python3
"""Read one ordered page of City of Melbourne parking sensor reports."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/on-street-parking-bay-sensors/records"
WARNING = ("Sensor reports only. The City says sensors do not operate on public holidays "
           "and construction can block apparently vacant bays. Availability unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    area = parser.add_mutually_exclusive_group(required=True)
    area.add_argument("--zone", type=int, help="parking zone number")
    area.add_argument("--bay", type=int, help="kerbside ID")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    parser.add_argument("--limit", type=int, default=50, help="1–100 sensors (default 50)")
    parser.add_argument("--offset", type=int, default=0, help="number of sensors to skip")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--format", choices=("json", "geojson"))
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        parser.error("limit must be 1–100 and offset 0 to 10000 minus limit")
    if args.bbox:
        west, south, east, north = args.bbox
        where = f"in_bbox(location,{south},{west},{north},{east})"
    else:
        field, value = ("zone_number", args.zone) if args.zone is not None else ("kerbsideid", args.bay)
        if not 0 < value <= 2147483647:
            parser.error("expected a positive zone number or kerbside ID")
        where = f"{field}={value}"
    return args, URL + "?" + urlencode(dict(where=where, order_by="kerbsideid",
                                          limit=args.limit, offset=args.offset))


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp lacks UTC offset")
    return dt


def parse(data, args, now):
    total, rows = data["total_count"], data["results"]
    if type(total) is not int or total < 0 or not isinstance(rows, list):
        raise ValueError("invalid results or total_count")
    if total == 0:
        raise InvalidInput("no sensors reported for this filter, check the zone, ID or bounds")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    if len(rows) != min(args.limit, total - args.offset) or (args.bay and total != 1):
        raise ValueError("incomplete or inconsistent sensor page")
    records = []
    previous = 0
    for row in rows:
        bay, zone = row["kerbsideid"], row["zone_number"]
        if type(bay) is not int or bay <= previous or (zone is not None and type(zone) is not int):
            raise ValueError("invalid or unordered sensor identifiers")
        previous = bay
        if (args.zone and zone != args.zone) or (args.bay and bay != args.bay):
            raise ValueError("unexpected sensor outside filter")
        lon, lat = row["location"]["lon"], row["location"]["lat"]
        west, south, east, north = args.bbox or (144, -39, 146, -37)
        if not (144 < lon < 146 and -39 < lat < -37 and west <= lon <= east and south <= lat <= north):
            raise ValueError("unexpected sensor position")
        status = row["status_description"]
        if status not in ("Present", "Unoccupied"):
            raise ValueError("unrecognised sensor status")
        updated = timestamp(row["lastupdated"])
        changed = timestamp(row["status_timestamp"])
        if changed > now or updated > now:
            raise ValueError("future sensor timestamp")
        stale = (now - updated).total_seconds() > 900
        records.append(dict(kerbsideid=bay, zone_number=zone, longitude=lon, latitude=lat,
                            lastupdated=row["lastupdated"], status_timestamp=row["status_timestamp"],
                            reported_status=status, stale=stale,
                            sensor_status="unknown" if stale else status))
    end = args.offset + len(records)
    return records, dict(total_count=total, offset=args.offset, returned=len(records),
                         next_offset=end if end < total else None, paging_finished=end == total,
                         partial=len(records) < total, warning=WARNING,
                         latest_data=max((r["lastupdated"] for r in records), key=timestamp))


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args, url = arguments(argv)
        data = nzfetch.fetch_json(url, timeout=10, allowed_hosts=[HOST], max_bytes=150000)
        meta = provenance(url, "City of Melbourne", licence="CC BY 4.0")
        rows, page = parse(data, args, datetime.now(timezone.utc))
        meta.update(page)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid sensor data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, "City of Melbourne"),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code

    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"City of Melbourne | {url}\nRetrieved {meta['retrieved_at']} | {WARNING}")
        print(f"{len(rows)} of {page['total_count']} sensors, offset {args.offset}, "
              f"next offset {page['next_offset'] if page['next_offset'] is not None else 'none'}")
        for r in rows:
            reading = f"unknown (stale: {r['reported_status']})" if r['stale'] else r['sensor_status']
            print(f"Bay {r['kerbsideid']} | zone {r['zone_number'] or 'unknown'} | "
                  f"{r['longitude']}, {r['latitude']} (lon, lat) | {reading} at {r['status_timestamp']} | "
                  f"updated {r['lastupdated']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
