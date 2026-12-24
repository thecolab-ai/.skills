#!/usr/bin/env python3
"""Read Adelaide Metro scheduled departures and boarding stops."""
import html
import unicodedata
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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://gtfs.adelaidemetro.com.au/v1/static/latest/google_transit.zip"
ZONE = "Australia/Adelaide"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def search_key(value):
    return plain(value)


def table(feed, name, columns):
    with feed.open(name + ".txt") as member:
        rows = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig", newline=""), strict=True)
        header = next(rows, [])
        if len(set(header)) != len(header) or not set(columns.split()).issubset(header):
            raise ValueError(f"Missing or duplicate columns in {name}")
        for row in rows:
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


def services(feed, target):
    column = DAYS[target.weekday()]
    active = set()
    regular = index(table(feed, "calendar", f"service_id start_date end_date {column}"), "service_id")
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
    return active


def stops(feed, skipped):
    seen = set()
    columns = "stop_id stop_code stop_name stop_desc stop_lat stop_lon location_type"
    for row in table(feed, "stops", columns):
        if row["location_type"] not in ("", "0"):
            continue
        key = row["stop_id"]
        if not key.strip() or key in seen:
            raise ValueError("Missing or duplicate stop ID")
        seen.add(key)
        try:
            lon, lat = float(row["stop_lon"]), float(row["stop_lat"])
            if not (-180 <= lon <= 180 and -90 <= lat <= 90 and row["stop_name"].strip()):
                raise ValueError("Invalid stop name or coordinates")
        except ValueError:
            skipped.append(row)
            continue
        yield dict(stop_id=row["stop_id"], stop_code=row["stop_code"], name=row["stop_name"],
                   description=row["stop_desc"], lon=lon, lat=lat)


def search(records, args, meta, skipped):
    query = search_key(args.query)
    code = args.query.strip().casefold()
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    found = [s for s in records.values()
             if (query in search_key(s["name"]) or code == s["stop_code"].casefold())
             and west <= s["lon"] <= east and south <= s["lat"] <= north]
    if not found:
        if any(not s["stop_name"].strip() or query in search_key(s["stop_name"])
               or code == s["stop_code"].casefold() for s in skipped):
            raise ValueError("No match among readable stops, but an unreadable stop could match. " + meta["warning"])
        raise InputError("No boarding stops match this name or code and area")
    meta["total"] = len(found)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]}}
                                 for s in found], meta)
    return result_envelope(found, meta)


def departures(feed, stop, target):
    if "frequencies.txt" in feed.namelist():
        raise ValueError("Frequency-based schedules unsupported")
    active = services(feed, target)
    trips = index(table(feed, "trips", "trip_id service_id route_id trip_headsign"), "trip_id")
    routes = index(table(feed, "routes", "route_id route_short_name route_long_name route_type"), "route_id")
    columns = "stop_id trip_id stop_sequence departure_time pickup_type timepoint stop_headsign pickup_booking_rule_id"
    # Adelaide labels most final arrivals as regular pickup points.
    last_sequence = {}
    candidates = []
    for row in table(feed, "stop_times", columns):
        key = row["trip_id"]
        seq = int(row["stop_sequence"])
        last_sequence[key] = max(seq, last_sequence.get(key, -1))
        if row["stop_id"] == stop and row["pickup_type"] != "1":
            candidates.append(row)
    if not last_sequence:
        raise ValueError("Empty stop_times table")
    calls = []
    for row in candidates:
        if int(row["stop_sequence"]) == last_sequence[row["trip_id"]]:
            continue
        trip = trips[row["trip_id"]]
        if not trip["service_id"]:
            raise ValueError("Missing trip service ID")
        if trip["service_id"] not in active:
            continue
        route = routes[trip["route_id"]]
        when = row["departure_time"]
        if not re.fullmatch(r"\d{1,2}:[0-5]\d:[0-5]\d", when):
            raise ValueError("Missing or invalid departure time")
        if row["pickup_type"] not in ("", "0", "2", "3") or row["timepoint"] not in ("", "0", "1"):
            raise ValueError("Unknown GTFS pickup or timepoint")
        calls.append(dict(departure_time=when.zfill(8), trip_id=row["trip_id"], route_id=route["route_id"],
                          route=route["route_short_name"], route_name=route["route_long_name"],
                          route_type=route["route_type"], headsign=row["stop_headsign"] or trip["trip_headsign"],
                          pickup_type=row["pickup_type"] or "0", booking_rule=row["pickup_booking_rule_id"] or None,
                          approximate=row["timepoint"] == "0"))
    return sorted(calls, key=lambda row: row["departure_time"])


def read_feed(raw, args, today, meta):
    with zipfile.ZipFile(io.BytesIO(raw)) as feed:
        names = feed.namelist()
        if len(names) != len(set(names)) or sum(m.file_size for m in feed.infolist()) > 350_000_000:
            raise ValueError("Oversized or duplicate GTFS members")
        info, = table(feed, "feed_info", "feed_start_date feed_end_date feed_version")
        start, end = day(info["feed_start_date"]), day(info["feed_end_date"])
        if not start <= today <= end:
            raise ValueError(f"Feed stale or not yet valid ({start} to {end})")
        meta.update(latest_data=f"{start}/{end}", feed_version=info["feed_version"],
                    timezone=ZONE, paging_complete=True, scheduled_only=True)
        skipped = []
        records = index(stops(feed, skipped), "stop_id")
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped),
                        warning=f"Skipped unreadable boarding stops ({len(skipped)}): " + ", ".join(s["stop_id"] for s in skipped))
        if args.command == "stops":
            return search(records, args, meta, skipped)
        if args.stop_id in {s["stop_id"] for s in skipped}:
            raise ValueError("The record for this stop is unreadable. " + meta["warning"])
        if args.stop_id not in records:
            raise InputError("Unknown boarding stop ID. Use stops to translate a stop code")
        target = args.date or today
        if not start <= target <= end:
            raise InputError(f"Service date outside feed ({start} to {end})")
        calls = departures(feed, args.stop_id, target)
        meta.update(service_date=str(target), stop=records[args.stop_id], total=len(calls))
        if not calls:
            meta["warning"] = (meta.get("warning", "") + " No scheduled pickups listed for this stop and date. Check the operator for current service.").strip()
        return result_envelope(calls, meta)


def run(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("stops", help="find boarding stops")
    find.add_argument("query", help="name fragment or exact public stop code")
    add_spatial_arguments(find)
    board = sub.add_parser("departures", help="scheduled pickups for one stop ID")
    board.add_argument("stop_id")
    board.add_argument("--date", type=date.fromisoformat, help="service date YYYY-MM-DD (default Adelaide today)")
    for command in (find, board):
        command.add_argument("--json", action="store_true")
    meta = provenance(URL, "Adelaide Metro", licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.command == "stops" and not search_key(args.query):
            raise InputError("Provide a stop name or code")
        zone = ZoneInfo(ZONE)
        raw, _, _ = nzfetch.fetch_bytes(URL, timeout=30, allowed_hosts={"gtfs.adelaidemetro.com.au"}, same_page=True)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        return read_feed(raw, args, now.astimezone(zone).date(), meta)
    except InputError as exc:
        return error_envelope(2, str(exc) + (" " + meta["warning"] if meta.get("warning") else ""), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"System time zone data required for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (csv.Error, ValueError, KeyError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        return error_envelope(6, f"Invalid GTFS feed: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"Adelaide Metro GTFS {meta['latest_data']} · retrieved {meta['retrieved_at']}\n{URL}")
        print(f"{meta['total']} results")
        if meta.get("warning"):
            print(meta["warning"])
        if "stop" in meta:
            print(f"{meta['stop']['name']} · scheduled {meta['service_date']} ({ZONE}, 24+ = following day)")
            for r in data["results"]:
                note = " approximate" if r["approximate"] else ""
                if r["pickup_type"] != "0" or r["booking_rule"]:
                    note += f" pickup type {r['pickup_type']}, booking rule {r['booking_rule']}"
                print(f"{r['departure_time']}  {r['route'] or r['route_id']}  {r['headsign']}{note}")
        else:
            for s in data["results"]:
                print(f"ID {s['stop_id']} · code {s['stop_code']} · {s['name']} · {s['description']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
