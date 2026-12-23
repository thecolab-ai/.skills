#!/usr/bin/env python3
"""Read NSW SharkSmart tagged shark detection messages from the public map."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://map-v2.pivotanalytics.com.au/api/geojson/VR4G2?days=1"
PAGE = "https://www.sharksmart.nsw.gov.au/shark-activity"
PUBLISHER = "NSW Department of Primary Industries and Regional Development"
LICENCE = "NSW copyright, third-party rights may apply"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au."
NOTICE = ("Partial coverage. Receiver points only. Messages can repeat for the same tagged shark. "
          "The feed has no overall update time. Availability and delays are unknown. "
          "Detections and missing messages cannot establish current shark location or beach safety.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(obj, key):
    value = obj[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Missing or malformed {key}")
    return value


def parse_feed(data, now):
    if (data["type"] != "FeatureCollection" or "error" in data or "next" in data
            or data.get("links") or data.get("exceededTransferLimit")
            or data["crs"]["properties"]["name"] != "urn:ogc:def:crs:OGC:1.3:CRS84"
            or not isinstance(data["features"], list) or len(data["features"]) != 40):
        raise ValueError("Incomplete or changed NSW SharkSmart receiver layer")
    ids, seen = set(), set()
    rows = []
    zone = ZoneInfo("Australia/Sydney")
    for item in data["features"]:
        point, props = item["geometry"], item["properties"]
        lon, lat, _ = point["coordinates"]
        if (item["type"] != "Feature" or point["type"] != "Point" or not 140 <= lon <= 155
                or not -38 <= lat <= -28 or type(props["id"]) is not int or props["id"] in ids):
            raise ValueError("Invalid or duplicate receiver point")
        ids.add(props["id"])
        beach, suburb = field(props, "beachName"), field(props, "suburb")
        messages = props["_notifications"]
        # The map sometimes reports a count of one with an empty message array.
        count = props["notifications"]
        if (not isinstance(messages, list) or type(count) is not int
                or (count != len(messages) and not (count == 1 and not messages))):
            raise ValueError("Inconsistent SharkSmart detection list")
        for entry in messages:
            stamp = field(entry, "detectionDate")
            if field(entry, "title") != "Tagged shark detection" or not stamp.endswith("Z"):
                raise ValueError("Unknown notification type or time zone")
            when = datetime.fromisoformat(stamp[:-1] + "+00:00")
            message = field(entry, "message")
            key = props["id"], when, message
            if key in seen or not timedelta(0) <= now - when <= timedelta(days=1):
                raise ValueError("Duplicate or out-of-window detection in one-day layer")
            seen.add(key)
            rows.append(dict(receiver_id=props["id"], beach=beach, suburb=suburb,
                             longitude=lon, latitude=lat, detected_utc=stamp,
                             detected_local=when.astimezone(zone).isoformat(), message=message))
    if not rows:
        raise ValueError("No dated detection messages in the one-day layer. Coverage unknown.")
    return sorted(rows, key=lambda r: datetime.fromisoformat(r["detected_local"]), reverse=True)


def lookup(args):
    data = nzfetch.fetch_json(SOURCE, timeout=12, allowed_hosts={"map-v2.pivotanalytics.com.au"},
                              max_bytes=3000000)
    try:
        rows = parse_feed(data, datetime.now(timezone.utc))
    except ZoneInfoNotFoundError:
        raise
    except (TypeError, KeyError) as exc:
        raise ValueError("Unexpected SharkSmart map structure") from exc
    selected = rows
    if args.beach is not None:
        selected = [r for r in rows if r["beach"].casefold() == args.beach.strip().casefold()]
        if not selected:
            raise InputError("Beach label absent from one-day messages. Coverage unknown.")
    if args.bbox:
        west, south, east, north = args.bbox
        selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        if not selected:
            raise InputError("No matching receiver messages in this box. Coverage unknown.")
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=selected[0]["detected_utc"])
    meta.update(feed_total=len(rows), returned=len(selected), paging_complete=True, partial=True,
                warning=NOTICE, attribution=CREDIT, map_url=PAGE, time_zone="Australia/Sydney")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--beach", help="case-insensitive exact beach label from messages")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format=json" in argv or "--format=geojson" in argv or any(
        pair in (("--format", "geojson"), ("--format", "json")) for pair in zip(argv, argv[1:]))
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"Latest matching detection {meta['latest_data']} | retrieved {meta['retrieved_at']} | {SOURCE}")
        print(f"{meta['returned']} of {meta['feed_total']} messages (one-day layer, NSW AEST or AEDT)")
        print(NOTICE, CREDIT, PAGE, sep="\n")
        for r in payload["results"]:
            print(f"\n{r['detected_local']} | {r['beach']}, {r['suburb']} | receiver {r['receiver_id']}")
            print(r["message"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
