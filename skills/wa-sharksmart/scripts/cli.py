#!/usr/bin/env python3
"""Read recent SharkSmart WA map reports, not a beach safety assessment."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.sharksmart.com.au"
MAP = "https://www.sharksmart.com.au/shark-activity/"
FEED = MAP + "detection-feed?date_range="
PUBLISHER = "SharkSmart WA, Government of Western Australia"
LICENCE = "© State of Western Australia. See https://www.sharksmart.com.au/copyright/"
WINDOWS = {1: "01", 7: "02", 30: "03"}
KINDS = ("detection", "sighting")
AWST = timezone(timedelta(hours=8), "AWST")
NOTE = ("Feed times may differ from observations. Reports can include carcasses and repeat detections. "
        "Coverage and update time unknown. No inference about safety or beach closures.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True)
    activity = sub.add_parser("activity", help="Recent map reports", allow_abbrev=False)
    activity.add_argument("--location", help="substring of the map location")
    activity.add_argument("--days", type=int, choices=WINDOWS, default=7, help="rolling days by feed timestamp")
    activity.add_argument("--kind", choices=KINDS)
    activity.add_argument("--json", action="store_true")
    add_spatial_arguments(activity)
    args = parser.parse_args(argv)
    if args.location is not None and not args.location.strip():
        raise InvalidInput("Location must not be blank")
    return args


def text(value):
    return isinstance(value, str) and value.strip() and "\ufffd" not in value


def parse_feed(payload, now):
    if not isinstance(payload, dict) or set(payload) != {"feed"} or not isinstance(payload["feed"], list):
        raise ValueError("Unexpected SharkSmart feed or paging fields")
    if not payload["feed"]:
        raise ValueError("Empty feed. Activity unknown.")
    rows = []
    seen = set()
    for group in payload["feed"]:
        if not isinstance(group, dict) or group.get("type") not in KINDS or not text(group.get("location")):
            raise ValueError("Invalid map location or report type")
        lon, lat = group.get("longitude"), group.get("latitude")
        if (type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (108 <= lon <= 130 and -37 <= lat <= -10)):
            raise ValueError("Invalid Western Australian map point")
        items = group.get("list")
        if not isinstance(items, list) or not items:
            raise ValueError("Missing reports at map point")
        timestamps = []
        for pair in items:
            if not isinstance(pair, list) or len(pair) != 2 or not text(pair[0]) or not isinstance(pair[1], dict):
                raise ValueError("Invalid SharkSmart report")
            message, item = pair
            stamp = item.get("timestamp")
            if type(stamp) is not int or not 0 < stamp <= now.timestamp():
                raise ValueError("Missing, invalid or future feed timestamp")
            if item.get("location") != group["location"] or not text(item.get("species")):
                raise ValueError("Missing species or mismatched location")
            key = (message, stamp)
            if key in seen:
                raise ValueError("Duplicate SharkSmart report")
            seen.add(key)
            timestamps.append(stamp)
            rows.append(dict(kind=group["type"], location=item["location"], species=item["species"],
                             feed_time=datetime.fromtimestamp(stamp, AWST).isoformat(),
                             message=message, longitude=lon, latitude=lat))
        if max(timestamps) != group.get("timestamp"):
            raise ValueError("Map point and latest report timestamp disagree")
    return sorted(rows, key=lambda row: row["feed_time"], reverse=True)


def run(argv):
    url = MAP
    try:
        args = arguments(argv)
        url = FEED + WINDOWS[args.days]
        data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=10, max_bytes=4_000_000)
        now = datetime.now(AWST)
        reports = parse_feed(data, now)
        cutoff = (now - timedelta(days=args.days)).isoformat()
        recent = [row for row in reports if row["feed_time"] >= cutoff]
        if not recent:
            raise ValueError("No feed timestamp in requested window. Feed may be stale. Activity unknown.")
        location = (args.location or "").strip().casefold()
        left, bottom, right, top = args.bbox or (-180, -90, 180, 90)
        rows = [r for r in recent if location in r["location"].casefold()
                and (not args.kind or r["kind"] == args.kind)
                and left <= r["longitude"] <= right and bottom <= r["latitude"] <= top]
        if not rows:
            raise InvalidInput("No matching reports in this feed. Location and activity unconfirmed.")
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=reports[0]["feed_time"],
                          retrieved_at=now.isoformat())
        meta.update(map_url=MAP, window_start=cutoff, feed_total=len(reports), in_window=len(recent),
                    returned=len(rows), paging_finished=True, note=NOTE)
        if args.format == "geojson":
            features = [{"type": "Feature", "properties": r,
                         "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                        for r in rows]
            return geojson_envelope(features, meta)
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except (ValueError, nzfetch.UnexpectedReply) as exc:
        return error_envelope(6, str(exc), provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, PUBLISHER), retry_after=getattr(exc, "retry_after", None))


def main(argv):
    output = run(argv)
    if "--json" in argv or "--format=geojson" in argv or ("--format" in argv and "geojson" in argv):
        print(json.dumps(output, ensure_ascii=False, allow_nan=False))
    elif "error" in output:
        print(output["error"]["message"], file=sys.stderr)
    else:
        meta = output["meta"]
        print(f'{PUBLISHER} | {meta["source_url"]} | retrieved {meta["retrieved_at"]}')
        print(f'{meta["returned"]} matching reports of {meta["in_window"]} in window. {NOTE}')
        for row in output["results"]:
            print(f'{row["feed_time"]} AWST | {row["kind"]} | {row["location"]} | {row["message"]}')
    return output.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
