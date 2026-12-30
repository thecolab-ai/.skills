#!/usr/bin/env python3
"""Read NSW public transport stops and scheduled departures."""
import argparse
import csv
import io
import json
import re
import sys
import unicodedata
import tempfile
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/d1f68d4f-b778-44df-9823-cf2fa922e47f/resource/67974f14-01bf-47b7-bfa5-c7f2f8a950ca/download/full_greater_sydney_gtfs_static_0.zip"
CATALOGUE = f"https://{HOST}/data/api/3/action/package_show?id=timetables-complete-gtfs"
ZONE = "Australia/Sydney"
TAIL = 32768
CHUNK = 30_000_000
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


import html, re, unicodedata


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
    return re.sub(r"[\W_]+", " ", plain(value)).strip()


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def catalogue():
    raw = checked_bytes(CATALOGUE, timeout=15, max_bytes=500_000, allowed_hosts={HOST},
                        expect_json=True, accept="application/json,*/*")
    return json.loads(raw)


def part(start, end):
    raw = checked_bytes(URL, timeout=50, max_bytes=end-start, allowed_hosts={HOST},
                        headers={"Range": f"bytes={start}-{end-1}"})
    if len(raw) != end - start:
        raise ValueError("Incomplete GTFS byte range")
    return raw


def download(temp, args, today, meta):
    info = catalogue()
    if info["success"] is not True or info["result"]["name"] != "timetables-complete-gtfs":
        raise ValueError("Unexpected GTFS catalogue")
    size, = [r["size"] for r in info["result"]["resources"] if r["url"] == URL]
    if type(size) is not int or not TAIL < size < 800_000_000:
        raise ValueError("Invalid archive length")
    # Keep offsets intact in an anonymous sparse file. Read only the groups
    # needed for this query. The ZIP reader checks each consumed member CRC.
    temp.seek(size - TAIL)
    temp.write(part(size - TAIL, size))
    with zipfile.ZipFile(temp) as feed:
        names = feed.namelist()
        if len(set(names)) != len(names) or sum(m.file_size for m in feed.infolist()) > 2_500_000_000:
            raise ValueError("Oversized or duplicate GTFS members")
        groups = [("agency.txt", "stops.txt", "routes.txt", "calendar.txt", "calendar_dates.txt")]
        if args.command == "departures":
            groups.append(("trips.txt", "stop_times.txt", "notes.txt"))
        for group in groups:
            entries = [feed.getinfo(name) for name in group]
            start = min(i.header_offset for i in entries)
            end = max(i.header_offset for i in entries)
            end = min([i.header_offset for i in feed.infolist() if i.header_offset > end] + [size])
            if not 0 <= start < end <= size or end-start > 100_000_000:
                raise ValueError("Unexpected GTFS member layout")
            temp.seek(start)
            for pos in range(start, end, CHUNK):
                temp.write(part(pos, min(pos + CHUNK, end)))
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        return read_feed(feed, args, today, meta)


def warn(meta, message, skipped=False):
    meta["partial"] = True
    meta.setdefault("warnings", []).append(message)
    if skipped:
        meta["skipped_count"] = meta.get("skipped_count", 0) + 1


def access(raw, meta, label):
    raw = raw.strip()
    if raw not in ("", "0", "1", "2"):
        warn(meta, f"Unknown wheelchair flag for {label}")
        return None
    return raw or None


def table(feed, name, columns, meta, active_trips=None, *, id_field=None, damaged=None):
    with feed.open(name + ".txt") as member:
        rows = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig", newline=""), strict=True)
        header = next(rows, [])
        if len(set(header)) != len(header) or not set(columns.split()).issubset(header):
            raise ValueError(f"Missing or duplicate columns in {name}")
        trip_column = header.index("trip_id") if active_trips is not None else None
        has_records = False
        malformed = False
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                malformed = True
                # Keep identifiable keys so a full copy cannot appear unique.
                if damaged is not None:
                    column = header.index(id_field)
                    if column < len(row) and row[column].strip():
                        damaged.add(row[column])
                    elif name == "calendar_dates":
                        raise ValueError("Unidentifiable calendar exception")
                if active_trips is not None and trip_column < len(row):
                    active_trips.pop(row[trip_column], None)
                warn(meta, f"Skipped malformed {name} row {rows.line_num} ({row[0]})", skipped=True)
                continue
            has_records = True
            if active_trips is None or row[trip_column] in active_trips:
                yield dict(zip(header, row))
        if not has_records and (malformed or active_trips is not None):
            raise ValueError(f"No readable rows in {name}")


def index(feed, name, columns, key, meta):
    records = {}
    duplicates = set()
    rows = table(feed, name, columns, meta, id_field=key, damaged=duplicates)
    for pos, row in enumerate(rows, 2):
        value = row[key]
        if not value.strip():
            label = f" ({row['stop_name']})" if "stop_name" in row else ""
            warn(meta, f"Skipped row {pos} missing {key}{label}", skipped=True)
        elif value in records or value in duplicates:
            if value in records:
                del records[value]
                duplicates.add(value)
                warn(meta, f"Skipped first copy of duplicate {key} {value}", skipped=True)
            warn(meta, f"Skipped duplicate {key} {value}", skipped=True)
        else:
            records[value] = row
    for value in duplicates.intersection(records):
        del records[value]
        warn(meta, f"Skipped duplicate {key} {value}", skipped=True)
    if not records:
        raise ValueError(f"Empty {key} table")
    return records


def day(raw):
    if not re.fullmatch(r"[0-9]{8}", raw):
        raise ValueError("Malformed GTFS date")
    return datetime.strptime(raw, "%Y%m%d").date()


def services(feed, regular, target, meta):
    column = DAYS[target.weekday()]
    active = set()
    covered = False
    for key, row in regular.items():
        first, last = row["start_date"], row["end_date"]
        if first <= target <= last:
            covered = True
            if row[column] == "1":
                active.add(key)

    changed = set()
    invalid = set()
    for row in table(feed, "calendar_dates", "service_id date exception_type", meta,
                     id_field="service_id", damaged=invalid):
        key = row["service_id"]
        try:
            when = day(row["date"])
        except ValueError:
            if not key.strip():
                raise ValueError("Unidentifiable calendar exception") from None
            invalid.add(key)
            warn(meta, f"Skipped undated exception and service {key}", skipped=True)
            continue
        if when != target:
            continue
        if not key.strip():
            raise ValueError("Unidentifiable calendar exception")
        if key not in regular or key in changed or row["exception_type"] not in ("1", "2"):
            invalid.add(key)
            warn(meta, f"Skipped invalid or conflicting exception and service {key}", skipped=True)
            continue
        changed.add(key)
        if row["exception_type"] == "1":
            active.add(key)
        else:
            active.discard(key)
    active.difference_update(invalid)
    if not covered and not active:
        raise ValueError("No service calendar covers this date")
    return active


def stops(feed, meta):
    columns = "stop_id stop_name stop_lat stop_lon location_type parent_station wheelchair_boarding platform_code stop_code"
    for row in index(feed, "stops", columns, "stop_id", meta).values():
        if row["location_type"] in ("1", "2", "3", "4"):
            continue
        key = row["stop_id"]
        if row["location_type"] not in ("", "0"):
            warn(meta, f"Skipped invalid stop ID or type for {row['stop_name']} ({key})", skipped=True)
            continue
        try:
            lon, lat = float(row["stop_lon"]), float(row["stop_lat"])
            if not (-180 <= lon <= 180 and -90 <= lat <= 90 and row["stop_name"].strip()):
                raise ValueError("Invalid stop name or coordinates")
        except ValueError:
            warn(meta, f"Skipped stop {key} with invalid name or coordinates", skipped=True)
            continue
        yield dict(stop_id=row["stop_id"], name=row["stop_name"],
                   lon=lon, lat=lat, platform=row["platform_code"] or None, stop_code=row["stop_code"],
                   wheelchair_boarding=access(row["wheelchair_boarding"], meta, f"stop {key}"),
                   parent_station=row["parent_station"] or None)


def search(records, args, meta):
    query = search_key(args.query)
    stop_id = args.query.strip().casefold()
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    # A numbered boarding point is a whole number, even in a name fragment.
    numbered = re.search(r"\b(platform|wharf|bay|stand) \d+$", query)
    suffix = r"(?!\d)" if numbered and not args.number_prefix else ""
    pattern = re.compile(re.escape(query) + suffix)
    found = [s for s in records.values()
             if (pattern.search(search_key(s["name"])) or stop_id == s["stop_id"].casefold()
                 or stop_id == (s["parent_station"] or "").casefold())
             and west <= s["lon"] <= east and south <= s["lat"] <= north]
    if not found:
        if meta.get("skipped_count"):
            raise ValueError("No verified match after skipping unreadable stops")
        raise InputError("No boarding stops match this name or ID and area")
    meta["total"] = len(found)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]}}
                                 for s in found], meta)
    return result_envelope(found, meta)


def note(notes, code):
    return notes[code]["note_text"] if code else None


def departures(feed, stop, active, regular, meta):
    if "frequencies.txt" in feed.namelist():
        raise ValueError("Frequency-based schedules unsupported")
    agencies = index(feed, "agency", "agency_id agency_name agency_timezone", "agency_id", meta)
    notes = index(feed, "notes", "note_id note_text", "note_id", meta)
    route_columns = "route_id route_short_name route_long_name route_type route_desc agency_id exact_times"
    routes = index(feed, "routes", route_columns, "route_id", meta)
    trips = {}
    seen = set()
    trip_columns = "trip_id service_id route_id trip_headsign wheelchair_accessible trip_note"
    damaged = set()
    for trip in table(feed, "trips", trip_columns, meta, id_field="trip_id", damaged=damaged):
        key = trip["trip_id"]
        if not key.strip() or key in seen or trip["service_id"] not in regular:
            if trips.pop(key, None) is not None:
                warn(meta, f"Skipped first copy of duplicate trip {key}", skipped=True)
            warn(meta, f"Skipped invalid or duplicate trip {key} on route {trip['route_id']}", skipped=True)
            seen.add(key)
            continue
        seen.add(key)
        if trip["service_id"] in active:
            trips[key] = trip
    for key in damaged.intersection(trips):
        del trips[key]
        warn(meta, f"Skipped duplicate trip {key}", skipped=True)
    if not seen or (active and not trips):
        raise ValueError("Missing trip schedule")
    columns = "stop_id trip_id stop_sequence departure_time pickup_type stop_headsign timepoint stop_note"
    # The feed permits pickup at some final stops.
    # A sequence belongs to just one stop per trip, even on a loop.
    sequences = {key: [] for key in trips}
    selected = []
    for row in table(feed, "stop_times", columns, meta, trips):
        key = row["trip_id"]
        try:
            seq = int(row["stop_sequence"])
            if seq < 0 or not row["stop_id"].strip():
                raise ValueError
        except ValueError:
            warn(meta, f"Skipped trip {key} with invalid stop or sequence at {row['stop_id']}", skipped=True)
            del trips[key]
            continue
        sequences[key].append(seq)
        if row["stop_id"] == stop and row["pickup_type"] != "1":
            selected.append(row)
    last_sequence = {}
    for key in list(trips):
        steps = sequences.pop(key)
        if len(steps) < 2:
            warn(meta, f"Skipped trip {key} with incomplete stop times", skipped=True)
            del trips[key]
        elif len(steps) != len(set(steps)):
            warn(meta, f"Skipped trip {key} with duplicate stop sequence", skipped=True)
            del trips[key]
        else:
            last_sequence[key] = max(steps)
    calls = []
    for row in selected:
        if row["trip_id"] not in trips or int(row["stop_sequence"]) == last_sequence[row["trip_id"]]:
            continue
        trip = trips[row["trip_id"]]
        route = routes.get(trip["route_id"])
        agency = agencies.get(route["agency_id"]) if route else None
        if (not agency or agency["agency_timezone"] != ZONE or not agency["agency_name"].strip()
                or route["exact_times"] not in ("0", "1")
                or any(code and (code not in notes or not note(notes, code).strip())
                       for code in (row["stop_note"], trip["trip_note"]))):
            warn(meta, f"Skipped trip {row['trip_id']} with invalid route, operator or note", skipped=True)
            continue
        when = row["departure_time"]
        if (not re.fullmatch(r"\d{1,2}:[0-5]\d:[0-5]\d", when) or row["timepoint"] not in ("0", "1")
                or row["pickup_type"] not in ("", "0", "2", "3")):
            warn(meta, f"Skipped invalid call on trip {row['trip_id']} sequence {row['stop_sequence']}", skipped=True)
            continue
        calls.append(dict(departure_time=when.zfill(8), trip_id=row["trip_id"], route_id=route["route_id"],
                          route=route["route_short_name"], route_name=route["route_long_name"],
                          route_type=route["route_type"], trip_headsign=trip["trip_headsign"],
                          stop_headsign=row["stop_headsign"] or None,
                          pickup_type=row["pickup_type"] or "0",
                          operator=agency["agency_name"], network=route["route_desc"],
                          frequency_based=route["exact_times"] == "0",
                          approximate=route["exact_times"] == "0" or row["timepoint"] == "0",
                          stop_note=note(notes, row["stop_note"]), trip_note=note(notes, trip["trip_note"]),
                          wheelchair_accessible=access(trip["wheelchair_accessible"], meta,
                                                      f"trip {row['trip_id']}")))
    if not calls and meta.get("skipped_count"):
        raise ValueError("No verifiable departures")
    if not calls:
        meta.setdefault("warnings", []).append("No scheduled pickups listed. Check the operator before travelling.")
    return sorted(calls, key=lambda row: row["departure_time"])


def read_feed(feed, args, today, meta):
    columns = "service_id start_date end_date " + " ".join(DAYS)
    regular = index(feed, "calendar", columns, "service_id", meta)
    for key, row in list(regular.items()):
        try:
            row["start_date"], row["end_date"] = day(row["start_date"]), day(row["end_date"])
            if row["start_date"] > row["end_date"] or any(row[d] not in ("0", "1") for d in DAYS):
                raise ValueError
        except ValueError:
            warn(meta, f"Skipped invalid calendar for service {key}", skipped=True)
            del regular[key]
    if not regular:
        raise ValueError("No readable service calendars")
    start = min(r["start_date"] for r in regular.values())
    end = max(r["end_date"] for r in regular.values())
    if today > end:
        warn(meta, f"Expired feed through {end}. Current services unknown.")
    if today < start or (today > end and args.command != "stops" and not args.date):
        raise ValueError(f"Feed stale or not yet valid ({start} to {end})")
    meta.update(latest_data=f"{start}/{end}",
                timezone=ZONE, paging_complete=True, scheduled_only=True)
    records = {row["stop_id"]: row for row in stops(feed, meta)}
    if not records:
        raise ValueError("No readable boarding stops")
    if args.command == "stops":
        return search(records, args, meta)
    if args.stop_id not in records:
        if meta.get("skipped_count"):
            raise ValueError("Cannot verify stop ID after skipping unreadable stops")
        raise InputError("Unknown boarding stop ID. Use stops to find a boarding point")
    target = args.date or today
    if not start <= target <= end:
        raise InputError(f"Service date outside feed ({start} to {end})")
    calls = departures(feed, args.stop_id, services(feed, regular, target, meta), regular, meta)
    meta.update(service_date=str(target), stop=records[args.stop_id], total=len(calls))
    return result_envelope(calls, meta)


def run(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("stops", help="find boarding stops")
    find.add_argument("query", help="name fragment, stop ID or parent station ID")
    find.add_argument("--number-prefix", action="store_true", help="match longer boarding numbers too")
    add_spatial_arguments(find)
    board = sub.add_parser("departures", help="scheduled pickups for one stop ID")
    board.add_argument("stop_id", type=str.strip)
    board.add_argument("--date", type=date.fromisoformat, help="service date YYYY-MM-DD (default Sydney today)")
    for command in (find, board):
        command.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.command == "stops" and not search_key(args.query):
            raise InputError("Provide a stop name or ID")
        with tempfile.TemporaryFile() as temp:
            return download(temp, args, datetime.now(ZoneInfo(ZONE)).date(), meta)
    except InputError as exc:
        return error_envelope(2, " ".join([str(exc), *meta.get("warnings", [])]), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except (csv.Error, ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        return error_envelope(6, f"Invalid GTFS feed: {exc}", meta)


def wheelchair_label(code):
    return {"1": "accessible", "2": "inaccessible"}.get(code, "unknown")


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if data["error"]["code"] == 6:
            for warning in meta.get("warnings", []):
                print(warning, file=sys.stderr)
    else:
        print(f"{OWNER} · GTFS {meta['latest_data']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
        print(f"{meta['total']} results")
        if meta.get("skipped_count"):
            print("Skipped records", meta["skipped_count"])
        for warning in meta.get("warnings", []):
            print(warning)
        if "stop" in meta:
            stop = meta["stop"]
            print(f"{stop['name']} · scheduled {meta['service_date']} ({ZONE}, 24+ = following day)"
                  f" · wheelchair boarding {wheelchair_label(stop['wheelchair_boarding'])}")
            for r in data["results"]:
                note = " approximate" if r["approximate"] else ""
                if r["frequency_based"]:
                    note += " frequency based"
                if r["pickup_type"] != "0":
                    note += f" pickup type {r['pickup_type']}"
                headsign = r["stop_headsign"] or r["trip_headsign"]
                print(f"{r['departure_time']}  {r['network']} {r['route'] or r['route_id']}  {headsign}{note}"
                      f" · trip wheelchair access {wheelchair_label(r['wheelchair_accessible'])}")
                for message in (r["trip_note"], r["stop_note"]):
                    if message:
                        print(" ", message)
        else:
            for s in data["results"]:
                print(f"ID {s['stop_id']} · {s['name']} · platform {s['platform'] or 'unknown'}"
                      f" · wheelchair boarding {wheelchair_label(s['wheelchair_boarding'])}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
