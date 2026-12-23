#!/usr/bin/env python3
"""Read Tasmanian bus and ferry stops and scheduled departures."""
import argparse
import csv
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Tasmanian Department of State Growth"
URL = "https://www.transport.tas.gov.au/__data/assets/file/0011/557615/tas_gtfs.zip"
ZONE = "Australia/Hobart"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(feed, name, columns):
    with feed.open(name + ".txt") as member:
        rows = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig", newline=""), strict=True)
        header = next(rows, [])
        if len(set(header)) != len(header) or not set(columns.split()).issubset(header):
            raise ValueError(f"Missing or duplicate columns in {name}")
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"Malformed row in {name}")
            yield dict(zip(header, row))


def index(rows, key):
    records = {}
    for row in rows:
        if not row[key] or row[key] in records:
            raise ValueError(f"Missing or duplicate {key}")
        records[row[key]] = row
    if not records:
        raise ValueError(f"Empty {key} table")
    return records


def day(raw):
    if not re.fullmatch(r"[0-9]{8}", raw):
        raise ValueError("Malformed GTFS date")
    return datetime.strptime(raw, "%Y%m%d").date()


def services(feed, regular, target):
    column = DAYS[target.weekday()]
    active = set()
    for key, row in regular.items():
        first, last = day(row["start_date"]), day(row["end_date"])
        if first > last or row[column] not in ("0", "1"):
            raise ValueError("Invalid service calendar")
        if first <= target <= last and row[column] == "1":
            active.add(key)

    changed = set()
    for row in table(feed, "calendar_dates", "service_id date exception_type"):
        if day(row["date"]) != target:
            continue
        key = row["service_id"]
        if not key or key in changed or row["exception_type"] not in ("1", "2"):
            raise ValueError("Invalid or conflicting calendar exception")
        changed.add(key)
        if row["exception_type"] == "1":
            active.add(key)
        else:
            active.discard(key)
    if not active:
        raise InputError("No scheduled service found for this day. Check the operator")
    return active


def stops(feed):
    columns = "stop_id stop_code stop_name stop_desc stop_lat stop_lon location_type"
    for row in table(feed, "stops", columns):
        if row["location_type"] not in ("", "0"):
            continue
        lon, lat = float(row["stop_lon"]), float(row["stop_lat"])
        if not (-180 <= lon <= 180 and -90 <= lat <= 90 and row["stop_name"].strip()):
            raise ValueError("Invalid stop name or coordinates")
        yield dict(stop_id=row["stop_id"], stop_code=row["stop_code"], name=row["stop_name"],
                   description=row["stop_desc"], lon=lon, lat=lat)


def search(records, args, meta):
    query = args.query.strip().casefold()
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    found = [s for s in records.values()
             if (query in s["name"].casefold() or query == s["stop_code"].casefold())
             and west <= s["lon"] <= east and south <= s["lat"] <= north]
    if not found:
        raise InputError("No boarding stops match this name or code and area")
    meta["total"] = len(found)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]}}
                                 for s in found], meta)
    return result_envelope(found, meta)


def departures(feed, stop, active):
    if "frequencies.txt" in feed.namelist():
        raise ValueError("Frequency-based schedules unsupported")
    trips = index(table(feed, "trips", "trip_id service_id route_id trip_headsign"), "trip_id")
    routes = index(table(feed, "routes", "agency_id route_id route_short_name route_long_name route_type"), "route_id")
    agencies = index(table(feed, "agency", "agency_id agency_name agency_timezone"), "agency_id")
    columns = "stop_id trip_id stop_sequence departure_time pickup_type timepoint stop_headsign"
    # The feed allows pickup even at some final stops.
    last_sequence = {}
    selected = []
    for row in table(feed, "stop_times", columns):
        key = row["trip_id"]
        seq = int(row["stop_sequence"])
        last_sequence[key] = max(seq, last_sequence.get(key, -1))
        if row["stop_id"] == stop and row["pickup_type"] != "1":
            selected.append(row)
    calls = []
    for row in selected:
        if int(row["stop_sequence"]) == last_sequence[row["trip_id"]]:
            continue
        trip = trips[row["trip_id"]]
        if not trip["service_id"]:
            raise ValueError("Missing trip service ID")
        if trip["service_id"] not in active:
            continue
        route = routes[trip["route_id"]]
        agency = agencies[route["agency_id"]]
        if agency["agency_timezone"] not in ("Australia/Tasmania", ZONE) or not agency["agency_name"]:
            raise ValueError("Unexpected operator or time zone")
        when = row["departure_time"]
        if not re.fullmatch(r"\d{1,2}:[0-5]\d:[0-5]\d", when):
            raise ValueError("Missing or invalid departure time")
        if row["pickup_type"] not in ("", "0", "2", "3") or row["timepoint"] not in ("", "0", "1"):
            raise ValueError("Unknown GTFS pickup or timepoint")
        calls.append(dict(departure_time=when.zfill(8), trip_id=row["trip_id"], route_id=route["route_id"],
                          route=route["route_short_name"], route_name=route["route_long_name"],
                          route_type=route["route_type"], operator=agency["agency_name"],
                          trip_headsign=trip["trip_headsign"],
                          stop_headsign=row["stop_headsign"] or None,
                          pickup_type=row["pickup_type"] or "0",
                          approximate=row["timepoint"] == "0"))
    if not calls:
        raise InputError("No scheduled pickups found here on this service date. Service unknown")
    return sorted(calls, key=lambda row: row["departure_time"])


def read_feed(raw, args, today, meta):
    with zipfile.ZipFile(io.BytesIO(raw)) as feed:
        names = feed.namelist()
        if len(names) != len(set(names)) or sum(m.file_size for m in feed.infolist()) > 240_000_000:
            raise ValueError("Oversized or duplicate GTFS members")
        columns = "service_id start_date end_date " + " ".join(DAYS)
        regular = index(table(feed, "calendar", columns), "service_id")
        info = list(table(feed, "feed_info", "feed_start_date feed_end_date feed_version"))
        if len(info) != 1 or not info[0]["feed_version"]:
            raise ValueError("Missing or ambiguous feed information")
        start, end = day(info[0]["feed_start_date"]), day(info[0]["feed_end_date"])
        if not start <= today <= end:
            raise ValueError(f"Feed stale or not yet valid ({start} to {end})")
        meta.update(latest_data=f"{start}/{end}", feed_version=info[0]["feed_version"],
                    timezone=ZONE, paging_complete=True, scheduled_only=True)
        records = index(stops(feed), "stop_id")
        if args.command == "stops":
            return search(records, args, meta)
        if args.stop_id not in records:
            raise InputError("Unknown boarding stop ID. Use stops to translate a stop code")
        target = args.date or today
        if not start <= target <= end:
            raise InputError(f"Service date outside feed ({start} to {end})")
        calls = departures(feed, args.stop_id, services(feed, regular, target))
        meta.update(service_date=str(target), stop=records[args.stop_id], total=len(calls))
        return result_envelope(calls, meta)


def run(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("stops", help="find boarding stops")
    find.add_argument("query", help="name fragment or exact public stop code")
    add_spatial_arguments(find)
    board = sub.add_parser("departures", help="scheduled pickups for one stop ID")
    board.add_argument("stop_id")
    board.add_argument("--date", type=date.fromisoformat, help="service date YYYY-MM-DD (default Hobart today)")
    for command in (find, board):
        command.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.command == "stops" and not args.query.strip():
            raise InputError("Provide a stop name or code")
        raw, _, _ = nzfetch.fetch_bytes(URL, timeout=30, max_bytes=40_000_000,
                                        allowed_hosts={"www.transport.tas.gov.au"})
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        return read_feed(raw, args, now.astimezone(ZoneInfo(ZONE)).date(), meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (csv.Error, ValueError, KeyError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        return error_envelope(6, f"Invalid GTFS feed: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or "geojson" in argv or "--format=geojson" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · GTFS v{meta['feed_version']} {meta['latest_data']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
        print(f"{meta['total']} results")
        if "stop" in meta:
            print(f"{meta['stop']['name']} · scheduled {meta['service_date']} ({ZONE}, 24+ = following day)")
            for r in data["results"]:
                note = " approximate" if r["approximate"] else ""
                if r["pickup_type"] != "0":
                    note += f" pickup type {r['pickup_type']}"
                print(f"{r['departure_time']}  {r['operator']}  {r['route'] or r['route_id']}  {r['trip_headsign']}{note}")
        else:
            for s in data["results"]:
                print(f"ID {s['stop_id']} · code {s['stop_code']} · {s['name']} · {s['description']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
