#!/usr/bin/env python3
"""Read NSW On Demand service windows and booking rules."""
import argparse
import csv
import html
import io
import json
import re
import sys
import unicodedata
import zipfile
import zlib
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/a5ecd906-ce73-484c-8cea-fa6fecfe368e/resource/e25092cc-67a1-469c-b57a-20793c259486/download/ondemand_gtfsflex.zip"
ZONE = "Australia/Sydney"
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
    return re.sub(r"[\W_]+", " ", plain(value)).strip()


def table(feed, name, columns, skipped=None):
    with feed.open(name + ".txt") as member:
        rows = csv.reader(io.TextIOWrapper(member, encoding="utf-8-sig", newline=""), strict=True)
        header = [key.strip() for key in next(rows, [])]
        if len(set(header)) != len(header) or not set(columns.split()).issubset(header):
            raise ValueError(f"Missing or duplicate columns in {name}")
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                if skipped is None:
                    raise ValueError(f"Malformed row in {name}")
                skipped.append(f"{name} line {rows.line_num} (wrong column count)")
                continue
            yield dict(zip(header, row))


def index(rows, key, skipped=None):
    records = {}
    seen = set()
    for number, row in enumerate(rows, 2):
        value = row[key]
        if not value or value in seen:
            if skipped is None:
                raise ValueError(f"Missing or duplicate {key}")
            if value in records:
                del records[value]
                skipped.append(f"duplicate {key} {value}")
            skipped.append(f"{key} row {number} ({value or 'missing ID'})")
            continue
        seen.add(value)
        records[value] = row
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
    covered = False
    for key, row in regular.items():
        first, last = day(row["start_date"]), day(row["end_date"])
        if first > last or row[column] not in ("0", "1"):
            raise ValueError("Invalid service calendar")
        if first <= target <= last:
            covered = True
            if row[column] == "1":
                active.add(key)

    changed = set()
    for row in table(feed, "calendar_dates", "service_id date exception_type"):
        if day(row["date"]) != target:
            continue
        key = row["service_id"]
        if key not in regular or key in changed or row["exception_type"] not in ("1", "2"):
            raise ValueError("Invalid or conflicting calendar exception")
        changed.add(key)
        if row["exception_type"] == "1":
            active.add(key)
        else:
            active.discard(key)
    if not covered and not active:
        raise ValueError("No service calendar covers this date")
    return active


def locations(feed, skipped):
    geo = json.loads(feed.read("locations.geojson"))
    if geo["type"] != "FeatureCollection" or not geo["features"]:
        raise ValueError("Missing On Demand zones")
    zones = {}
    for number, feature in enumerate(geo["features"], 1):
        key = feature.get("id") if isinstance(feature, dict) else None
        if not isinstance(key, str) or not key.strip():
            skipped.append(f"zone feature {number} missing or invalid ID")
            continue
        properties = feature.get("properties")
        name = properties.get("stop_name") if isinstance(properties, dict) else None
        # Albury has repeated geometry with one name. Quarantine conflicting names.
        if not isinstance(name, str) or not name.strip() or zones.setdefault(key, name) != name:
            skipped.append(f"zone {key} missing or conflicting name")
            zones[key] = None
    stops = index(table(feed, "stops", "stop_id stop_name", skipped), "stop_id", skipped)
    groups = index(table(feed, "location_groups", "location_group_id location_group_name", skipped),
                   "location_group_id", skipped)
    hubs = {}
    invalid = set()
    for link in table(feed, "location_group_stops", "location_group_id stop_id"):
        key = link["location_group_id"]
        name = groups.get(key, {}).get("location_group_name")
        stop = stops.get(link["stop_id"], {}).get("stop_name")
        if not name or not stop:
            skipped.append(f"hub {key} missing stop or group for {link['stop_id']}")
            invalid.add(key)
            continue
        hubs.setdefault(key, dict(name=name, stops=[]))["stops"].append(stop)
    for key in invalid:
        hubs.pop(key, None)
    return zones, hubs


def endpoint(row, zones, hubs):
    area, group = row["location_id"], row["location_group_id"]
    if bool(area) == bool(group) or row["stop_id"] or row["stop_note"]:
        raise ValueError("Unexpected location or stop note")
    if row["pickup_type"] != "2" or row["drop_off_type"] != "2":
        raise ValueError("Unexpected pickup or drop-off type")
    start, end = row["start_pickup_drop_off_window"], row["end_pickup_drop_off_window"]
    if start > end or not all(re.fullmatch(r"[0-9]{2}:[0-5]\d:[0-5]\d", t) for t in (start, end)):
        raise ValueError("Invalid service window")
    if area and not zones.get(area):
        raise ValueError(f"Missing zone {area}")
    place = dict(name=zones[area], stops=[]) if area else hubs[group]
    return dict(**place, start=start, end=end, location_id=area or group,
                pickup_type=row["pickup_type"], drop_off_type=row["drop_off_type"])


def notice(rule):
    minimum, maximum = rule["prior_notice_duration_min"], rule["prior_notice_duration_max"]
    if rule["booking_type"] != "1" or not minimum.isdecimal():
        raise ValueError("Unsupported booking rule")
    if maximum and (not maximum.isdecimal() or int(maximum) < int(minimum)):
        raise ValueError("Invalid advance notice")
    return dict(min_minutes=int(minimum), max_minutes=int(maximum) if maximum else None,
                message=rule["message"] or None, info_url=rule["info_url"] or None,
                phone_number=rule.get("phone_number") or None)


def trip_details(key, trip, calls, rules, zones, hubs, routes, agencies, regular):
    pair = sorted(calls.get(key, []), key=lambda r: r["stop_sequence"])
    if [r["stop_sequence"] for r in pair] != ["1", "2"] or trip["trip_note"]:
        raise ValueError("Expected paired endpoints and no trip notes")
    rule, = {r[k] for r in pair for k in ("pickup_booking_rule_id", "drop_off_booking_rule_id")}
    booking = notice(rules[rule])
    origin, dest = [endpoint(r, zones, hubs) for r in pair]
    route = routes[trip["route_id"]]
    number, name = route["route_short_name"], route["route_long_name"]
    agency = agencies[route["agency_id"]]
    if not all((number, name, trip["trip_short_name"], agency["agency_name"])) or agency["agency_timezone"] != ZONE:
        raise ValueError("Missing service name or unexpected time zone")
    if trip["service_id"] not in regular:
        raise ValueError("Missing service calendar")
    access = trip.get("wheelchair_accessible") or None
    if access not in (None, "0", "1", "2"):
        raise ValueError("Unrecognised wheelchair accessibility code")
    return dict(route=number, name=name, operator=agency["agency_name"], trip_id=key,
                service_id=trip["service_id"], trip=trip["trip_short_name"],
                origin=origin, destination=dest, advance_notice=booking, wheelchair_accessible=access)


def read_feed(feed, args, today, meta):
    if len(set(feed.namelist())) != len(feed.namelist()) or sum(i.file_size for i in feed.infolist()) > 10_000_000:
        raise ValueError("Duplicate or oversized GTFS-Flex files")
    info, = table(feed, "feed_info", "feed_start_date feed_end_date feed_version")
    first, last = day(info["feed_start_date"]), day(info["feed_end_date"])
    meta.update(latest_data=str(day(info["feed_version"])), valid_from=str(first), valid_to=str(last), timezone=ZONE)
    if today < first or (today > last and not args.date):
        raise ValueError(f"Stale or future feed ({first} to {last})")
    target = args.date or today
    if not first <= target <= last:
        raise InputError(f"Outside the current timetable ({first} to {last})")
    meta.update(service_date=str(target), scheduled_only=True)
    regular = index(table(feed, "calendar", "service_id start_date end_date " + " ".join(DAYS)), "service_id")
    active = services(feed, regular, target)
    skipped = []

    def records(name, fields):
        return index(table(feed, name, fields, skipped), fields.split()[0], skipped)

    agencies = records("agency", "agency_id agency_name agency_timezone")
    routes = records("routes", "route_id route_short_name route_long_name agency_id")
    trip_rows = list(table(feed, "trips", "trip_id service_id route_id trip_short_name trip_note", skipped))
    trips = index(trip_rows, "trip_id", skipped)
    columns = "booking_rule_id booking_type prior_notice_duration_min prior_notice_duration_max message info_url"
    rules = records("booking_rules", columns)
    zones, hubs = locations(feed, skipped)
    calls = {}
    fields = ("trip_id stop_sequence start_pickup_drop_off_window end_pickup_drop_off_window "
              "pickup_booking_rule_id drop_off_booking_rule_id location_id location_group_id "
              "stop_id stop_note pickup_type drop_off_type")
    for row in table(feed, "stop_times", fields, skipped):
        calls.setdefault(row["trip_id"], []).append(row)
    for key in sorted(calls.keys() - {r["trip_id"] for r in trip_rows}):
        skipped.append(f"{key or 'unknown trip'} windows without a trip")
    for key in sorted(routes.keys() - {r["route_id"] for r in trip_rows}):
        skipped.append(f"{routes[key]['route_short_name']} route without trips")
    for key in sorted(active - {r["service_id"] for r in trip_rows}):
        skipped.append(f"{key} active service without trips")

    matches = []
    total = 0
    known_selection = False
    for key, trip in trips.items():
        try:
            record = trip_details(key, trip, calls, rules, zones, hubs, routes, agencies, regular)
        except (KeyError, ValueError) as exc:
            skipped.append(f"{key} ({exc})")
            continue
        scheduled = trip["service_id"] in active
        if scheduled:
            total += 1
        if args.route and args.route.casefold() != record["route"].casefold():
            continue
        if getattr(args, "operator", None) and search_key(args.operator) not in search_key(record["operator"]):
            continue
        origin, dest = record["origin"], record["destination"]
        labels = [record["name"], record["trip"], origin["name"], dest["name"], *origin["stops"], *dest["stops"]]
        if args.area and not any(search_key(args.area) in search_key(label) for label in labels):
            continue
        known_selection = True
        if not scheduled:
            continue
        matches.append(record)
    if skipped:
        meta.update(partial=True, skipped=len(skipped), skipped_records=skipped)
        if not matches:
            raise ValueError(f"Cannot verify a match. Skipped {len(skipped)} records: " + ", ".join(skipped))
    if not known_selection:
        raise InputError("No matching route, operator or area in this feed. Availability unknown")
    meta.update(total=total, returned=len(matches), paging_complete=True,
                note="Published windows only. Pickup and drop-off type 2 means phone the operator to arrange. "
                     "Preserve booking messages alongside numeric notice. Availability unknown.")
    if skipped:
        meta["note"] += f" Skipped {len(skipped)} records. " + ", ".join(skipped)
    if not matches:
        meta["note"] = "No scheduled windows listed for this selection and date. " + meta["note"]
    if today > last:
        meta["note"] = f"Expired feed through {last}. " + meta["note"]
    return result_envelope(matches, meta)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--route", type=str.strip, help="exact route code, e.g. D200")
    parser.add_argument("--area", type=str.strip, help="part of a route, trip, zone or hub stop name")
    parser.add_argument("--operator", type=str.strip, help="part of the agency name")
    parser.add_argument("--date", type=date.fromisoformat, help="service date YYYY-MM-DD (default Sydney today)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.route == "" or any(v is not None and not search_key(v) for v in (args.area, args.operator)):
            raise InputError("Empty route, operator or area")
        raw = checked_bytes(URL, timeout=20, max_bytes=2_000_000, allowed_hosts={HOST})
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        with zipfile.ZipFile(io.BytesIO(raw)) as feed:
            return read_feed(feed, args, datetime.now(ZoneInfo(ZONE)).date(), meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except (csv.Error, ValueError, TypeError, KeyError, AttributeError, OSError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as exc:
        return error_envelope(6, f"Invalid On Demand feed: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | feed {meta['latest_data']} | retrieved {meta['retrieved_at']}\n{URL}")
        print(f"{meta['returned']} of {meta['total']} windows for {meta['service_date']} ({ZONE})")
        print(meta["note"])
        for r in data["results"]:
            print(f"{r['route']} {r['trip']} ({r['operator']})")
            access = {"1": "yes", "2": "no"}.get(r["wheelchair_accessible"], "unknown")
            print("  Wheelchair access on trip", access)
            for place in (r["origin"], r["destination"]):
                print(f"  {place['name']} {place['start']}–{place['end']}", ", ".join(place["stops"]))
            rule = r["advance_notice"]
            limit = rule["max_minutes"] if rule["max_minutes"] is not None else "unknown"
            print(f"  Notice in minutes, min {rule['min_minutes']}, max {limit}.", rule["message"] or "",
                  rule["phone_number"] or "", rule["info_url"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
