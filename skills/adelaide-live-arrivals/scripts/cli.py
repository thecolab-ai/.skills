#!/usr/bin/env python3
"""Read future stop arrival predictions from Adelaide Metro GTFS Realtime."""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
HOST = "gtfs.adelaidemetro.com.au"
URL = "https://gtfs.adelaidemetro.com.au/v1/realtime/trip_updates/debug"
ZONE = "Australia/Adelaide"
MAX_AGE = 90
NOTE = ("Only future arrivals reported in this snapshot. Predictions may change and can include final stops. "
        "No boarding, departure, cancellation or full timetable information.")

# Parse the published text representation. Consume each message completely
# so a new field affecting an arrival cannot be silently ignored.
HEADER = re.compile(r'header { gtfs_realtime_version: "1.0" incrementality: FULL_DATASET timestamp: (\d+) }')
TRIP = re.compile(
    r'id: "([^"]+)" trip_update { trip { trip_id: "([^"]+)" start_date: "(\d{8})" '
    r'schedule_relationship: SCHEDULED route_id: "([^"]+)" direction_id: ([01]) } ')
CALL = re.compile(
    r'stop_time_update { stop_sequence: (\d+) arrival { time: (\d+) } (?:departure { time: \d+ } )?stop_id: "([^"]+)" } ')
END = re.compile(
    r'vehicle { id: "[^"]+" label: "[^"]+" '
    r'(?:\[transit_realtime\.tfnsw_vehicle_descriptor\] { wheelchair_accessible: \d+ } )?'
    r'} timestamp: (\d+) } }')


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(text, args, now, meta):
    zone = ZoneInfo(ZONE)

    def local(seconds):
        return datetime.fromtimestamp(seconds, zone).isoformat()

    header, *entities = " ".join(text.split()).split(" entity { ")
    match = HEADER.fullmatch(header)
    if not match:
        raise ValueError("Missing or changed full feed")
    if any(block.count("}") != block.count("{") + 1 for block in entities):
        raise ValueError("Unbalanced or truncated entity")
    created = int(match[1])
    meta.update(latest_data=local(created), timezone=ZONE, feed_age_seconds=now-created)
    if not -5 <= now-created <= MAX_AGE:
        raise ValueError("Stale or future feed timestamp. Predictions unknown")

    def parse_trip(block, trip):
        _, trip_id, start, route, direction = trip.groups()
        total = 0
        service_day = datetime.strptime(start, "%Y%m%d").date()
        if abs((service_day - datetime.fromtimestamp(created, zone).date()).days) > 1:
            raise ValueError("Unexpected trip service date")
        pos = trip.end()
        sequence = -1
        leading_marker = False
        previous_arrival = None
        selected = []
        conflicts = set()
        while call := CALL.match(block, pos):
            seq, predicted, stop = call.groups()
            arrival = int(predicted)
            if previous_arrival is None:
                leading_marker = seq == "999"
            if (int(seq) <= sequence or abs(arrival-created) > 86400
                    or (leading_marker and previous_arrival is not None and arrival < previous_arrival)):
                raise ValueError("Invalid stop sequence or arrival time")
            if previous_arrival is not None and arrival < previous_arrival:
                conflicts.update((sequence, int(seq)))
            pos = call.end()
            # Adelaide uses 999 at both ends, including before stop 2.
            if previous_arrival is not None or int(seq) != 999:
                sequence = int(seq)
            previous_arrival = arrival
            if arrival <= max(now, created):
                continue
            total += 1
            if args.stop_id and args.stop_id != stop:
                continue
            if args.route and args.route.casefold() != route.casefold():
                continue
            selected.append(dict(stop_id=stop, stop_sequence=int(seq), route_id=route, direction_id=direction,
                                 trip_id=trip_id, service_date=str(service_day), arrival_epoch=arrival,
                                 predicted_arrival=local(arrival)))
        end = END.fullmatch(block, pos)
        if previous_arrival is None or not end:
            raise ValueError("Incomplete or unexpected stop update or vehicle fields")
        updated = int(end[1])
        if not -5 <= now-updated <= MAX_AGE or updated > created:
            raise ValueError("Stale or inconsistent trip timestamp. Predictions unknown")
        for row in selected:
            if row["stop_sequence"] in conflicts:
                row["arrival_conflict"] = True
            row.update(trip_updated=local(updated), trip_age_seconds=now-updated)
        return total, selected

    def may_match(block):
        """Whether a skipped update could hold a call the user asked for."""
        stops = re.findall(r'\bstop_id: "([^"]+)"', block)
        # Rule out a stop only when every call names its stop.
        if args.stop_id and stops and len(stops) == block.count("stop_time_update {") and args.stop_id not in stops:
            return False
        routes = re.findall(r'\broute_id: "([^"]+)"', block)
        return not (args.route and routes and args.route.casefold() not in map(str.casefold, routes))

    ids, trips = {}, {}
    updates = []
    for index, block in enumerate(entities, 1):
        entity = re.match(r'id: "([^"]+)"', block)
        identifier = entity[1] if entity else f"entity #{index}"
        trip = TRIP.match(block)
        key = (trip[2], trip[3]) if trip else None
        ids.setdefault(identifier, set()).add(block)
        if trip:
            trips.setdefault(key, set()).add(block)
        updates.append((identifier, key, block, trip))

    seen = set()
    rows, skipped = [], []
    total = 0
    unread = 0
    for identifier, key, block, trip in updates:
        if len(ids[identifier]) > 1 or (trip and len(trips[key]) > 1):
            skipped.append(dict(entity_id=identifier, reason="Conflicting entity or trip updates"))
            unread += may_match(block)
            continue
        if block in seen:
            skipped.append(dict(entity_id=identifier, reason="Duplicate entity"))
            continue
        seen.add(block)
        if not trip:
            skipped.append(dict(entity_id=identifier, reason="Unsupported trip or schedule relationship"))
            unread += may_match(block)
            continue
        try:
            count, selected = parse_trip(block, trip)
        except ValueError as exc:
            skipped.append(dict(entity_id=identifier, reason=str(exc)))
            unread += may_match(block)
            continue
        total += count
        rows.extend(selected)

    warning = NOTE
    flagged = sum(bool(r.get("arrival_conflict")) for r in rows)
    if flagged:
        warning += f" Arrival times conflict with stop order for {flagged} returned predictions. Timing unreliable."
    if skipped:
        warning += f" Skipped {len(skipped)} trip updates. Counts cover verified trips only."
    if not rows:
        warning += " No verified future predictions match. Service unknown."
    meta.update(total=total, returned=len(rows), feed_trips=len(entities), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=True, warning=warning)
    if skipped and len(skipped) == len(entities):
        raise ValueError(f"No usable trip updates. First issue: {skipped[0]['reason']}")
    if unread and not rows:
        raise ValueError(f"No arrivals read, and {unread} skipped trip updates may match. Predictions unknown")
    if not total:
        raise ValueError("The feed lists no future arrivals at all. Predictions unknown")
    if not rows:
        raise InputError("No matching future predictions. Service unknown. Use a GTFS stop ID or route ID")
    rows.sort(key=lambda r: r["arrival_epoch"])
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stop-id", type=str.strip, help="exact GTFS stop ID, not public stop code")
    parser.add_argument("--route", type=str.strip, help="exact route ID")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
    try:
        args = parser.parse_args(argv)
        if args.stop_id == "" or args.route == "" or not (args.stop_id or args.route):
            raise InputError("Provide --stop-id or --route or both")
        text = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=12_000_000, same_page=True)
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
        return error_envelope(6, f"Cannot verify Adelaide predictions: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {URL}")
        print(f"Feed {meta['latest_data']} ({ZONE}) | {meta['returned']} of {meta['total']} future arrivals")
        print(meta["warning"])
        for item in meta["skipped"]:
            print(f"Skipped {item['entity_id']} | {item['reason']}")
        for row in data["results"]:
            if row.get("arrival_conflict"):
                print("Conflicting arrival order at sequence", row["stop_sequence"])
            print("{predicted_arrival} | stop {stop_id} | route {route_id} | trip {trip_id} "
                  "direction {direction_id} | service {service_date} | updated {trip_updated}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
