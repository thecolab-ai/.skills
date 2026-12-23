#!/usr/bin/env python3
"""Find Melbourne pedestrian sensors and read hourly or recent minute counts."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
ROOT = "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/pedestrian-counting-system-"
DATASETS = {"sensors": "sensor-locations", "hourly": "monthly-counts-per-hour",
            "recent": "past-hour-counts-per-minute"}
ZONE = "Australia/Melbourne"
PAGE = 100


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in DATASETS:
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("--json", action="store_true")
        if name == "sensors":
            sub.add_argument("name", nargs="?", help="part of sensor description or name")
            add_spatial_arguments(sub)
        else:
            sub.add_argument("location_id", type=int)
            if name == "hourly":
                sub.add_argument("day", help="Melbourne date YYYY-MM-DD")
    args = parser.parse_args(argv)
    if getattr(args, "location_id", 1) <= 0 or (args.command == "sensors" and args.name is not None and not args.name.strip()):
        raise InputError("Supply a positive location ID or a non-blank sensor name")
    return args


def records(dataset, params, meta):
    rows = []
    total = None
    while True:
        url = dataset + "/records?" + urlencode(dict(params, limit=PAGE, offset=len(rows)))
        if not rows:
            meta["source_url"] = url
        data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
        if not isinstance(data, dict) or type(data.get("total_count")) is not int:
            raise ValueError("Missing record count")
        if total is None:
            total = data["total_count"]
            if not 0 <= total <= (1000 if params["order_by"] == "location_id" else PAGE):
                raise ValueError("Unexpected record count. Results may contain duplicate readings.")
        batch = data.get("results")
        if (total != data["total_count"] or not isinstance(batch, list)
                or len(batch) != min(PAGE, total - len(rows))
                or any(not isinstance(row, dict) for row in batch)):
            raise ValueError("Changed or incomplete page")
        rows.extend(batch)
        if len(rows) == total:
            meta.update(total=total, paging_complete=True)
            return rows


def sensors(rows, args, meta):
    if not rows:
        raise ValueError("Sensor directory is empty")
    needle = (args.name or "").strip().casefold()
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    selected = []
    previous = 0
    for row in rows:
        ident = row["location_id"]
        lon, lat = row["longitude"], row["latitude"]
        if (type(ident) is not int or ident <= previous
                or type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (144 < lon < 146 and -39 < lat < -37)
                or any(not isinstance(row[k], str) or not row[k].strip()
                       for k in ("sensor_description", "sensor_name", "status"))
                or not {"installation_date", "note", "direction_1", "direction_2"} <= row.keys()):
            raise ValueError("Invalid or repeated sensor directory entry")
        previous = ident
        if (west <= lon <= east and south <= lat <= north
                and any(needle in row[k].casefold() for k in ("sensor_description", "sensor_name"))):
            selected.append(row)
    if not selected:
        raise InputError("No matching sensor in the published directory")
    meta.update(returned=len(selected), source_date=None,
                note="Directory currency unknown. Installation dates are per sensor. A does not guarantee operation.")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def counts(args, dataset, meta, now):
    zone = ZoneInfo(ZONE)
    hourly = args.command == "hourly"
    where = f"location_id={args.location_id}"
    if hourly:
        try:
            day = date.fromisoformat(args.day)
        except ValueError:
            raise InputError("Expected YYYY-MM-DD")
        if day.isoformat() != args.day or day > now.astimezone(zone).date() or day.year < 2009:
            raise InputError("Supply a Melbourne date from 2009 through today in YYYY-MM-DD form")
        where += f" AND sensing_date=date'{day}'"
        start = datetime(day.year, day.month, day.day, tzinfo=zone)
        dst_change = start.utcoffset() != (start + timedelta(days=1)).utcoffset()
        field, order = "pedestriancount", "hourday"
    else:
        end = now.replace(second=0, microsecond=0)
        start = end - timedelta(hours=1)
        where += f" AND sensing_datetime>=date'{start:%Y-%m-%dT%H:%M:00Z}' AND sensing_datetime<date'{end:%Y-%m-%dT%H:%M:00Z}'"
        meta.update(window_start=start.astimezone(zone).isoformat(), window_end_exclusive=end.astimezone(zone).isoformat())
        field, order = "total_of_directions", "sensing_datetime"
    rows = records(dataset, {"where": where, "order_by": order}, meta)
    if not rows:
        raise InputError("No readings for this ID and period. Check the sensor and date. Activity unknown.")
    seen = set()
    for row in rows:
        if (type(row["location_id"]) is not int or row["location_id"] != args.location_id
                or type(row[field]) is not int or row[field] < 0):
            raise ValueError("Unexpected sensor or pedestrian count")
        if hourly:
            key = row["hourday"]
            if type(key) is not int or not 0 <= key < 24 or row["sensing_date"] != args.day:
                raise ValueError("Unexpected hourly date or hour")
        else:
            key = datetime.fromisoformat(row["sensing_datetime"].replace("Z", "+00:00"))
            if key.tzinfo is None or not start <= key < end or key.second or key.microsecond:
                raise ValueError("Stale or invalid minute timestamp")
            local = key.astimezone(zone)
            if local.strftime("%Y-%m-%d") != row["sensing_date"] or local.strftime("%H:%M") != row["sensing_time"]:
                raise ValueError("Inconsistent local timestamp")
            row["local_time"] = local.isoformat()
        if key in seen:
            raise ValueError("Duplicate observation for the same sensor and time")
        seen.add(key)
    rows.sort(key=lambda row: row[order])
    partial = len(rows) != (24 if hourly else 60) or (hourly and dst_change)
    note = "Counts are pedestrian movements. Gaps are unknown. Sensors may be moved or offline."
    if hourly and dst_change:
        note += " Clock change day. Hour labels lack UTC offsets and may skip or combine hours."
    meta.update(returned=len(rows), partial=partial, unit="pedestrian movements", note=note,
                latest_data=f"{day} hour {max(seen):02d}" if hourly else max(seen).astimezone(zone).isoformat())
    return result_envelope(rows, meta)


def read(argv, now=None):
    meta = provenance(ROOT + DATASETS["sensors"], "City of Melbourne", licence="CC BY 4.0")
    meta["time_zone"] = ZONE
    try:
        args = arguments(argv)
        dataset = ROOT + DATASETS[args.command]
        meta["source_url"] = dataset
        if args.command == "sensors":
            return sensors(records(dataset, {"order_by": "location_id"}, meta), args, meta)
        return counts(args, dataset, meta, now or datetime.now(timezone.utc))
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Melbourne pedestrian data: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv or "--format=geojson" in argv or ("--format" in argv and "geojson" in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Melbourne | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} records | {ZONE} | {meta['note']}")
        if meta.get("partial"):
            print("PARTIAL time coverage")
        for r in data["results"]:
            if "hourday" in r:
                detail = f"{r['sensing_date']} hour {r['hourday']:02d} | {r['pedestriancount']} movements"
            elif "local_time" in r:
                detail = f"{r['local_time']} | {r['total_of_directions']} movements"
            else:
                detail = f"{r['sensor_description']} ({r['sensor_name']}) | {r['status']} | {r['note'] or ''}"
            print(f"{r['location_id']} | {detail}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
