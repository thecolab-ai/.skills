#!/usr/bin/env python3
"""Read the latest available sample in twelve Brisbane City Council gauge intervals."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = ("https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/"
        "telemetry-sensors-rainfall-and-stream-heights")
SENSORS = BASE + "-metadata/records?limit=100"
SOURCE = BASE + "/records?order_by=measured%20desc&limit=12"
PUBLISHER = "Brisbane City Council"
CREDIT = "Brisbane City Council, CC BY 4.0. Sensor metadata joined to recent raw readings."
NOTICE = ("Partial snapshot. Individual observation times vary. Unknown readings may reflect gaps or delays. "
          "AHD is an elevation datum. These readings cannot establish water depth, flood status or safety.")
AEST = timezone(timedelta(hours=10))
UNITS = {"Stream Height AHD": "m", "Rainfall": "mm"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def records(data, expected=None):
    rows = data["results"]
    total = data["total_count"]
    if ("error" in data or type(total) is not int or not isinstance(rows, list) or not rows
            or len(rows) != (expected or total) or total < len(rows)):
        raise ValueError("Incomplete Brisbane telemetry response")
    return rows


def reading(raw, kind):
    if raw in (None, "-"):
        return None
    if not isinstance(raw, str) or not re.fullmatch(r"-?\d+(?:\.\d+)?", raw):
        raise ValueError("Unexpected gauge reading")
    value = float(raw)
    if not math.isfinite(value) or (kind == "Rainfall" and value < 0):
        raise ValueError("Invalid gauge value")
    return value


def parse_feed(metadata, observations, now):
    gauges = records(metadata)
    samples = records(observations, 12)
    columns = {key for key in samples[0] if re.fullmatch(r"e\d+", key)}
    stamps = []
    for sample in samples:
        stamp = datetime.fromisoformat(sample["measured"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.minute % 5 or stamp.second or stamp.microsecond:
            raise ValueError("Invalid sample time")
        if stamps and stamps[-1] - stamp != timedelta(minutes=5):
            raise ValueError("Duplicate or missing telemetry interval")
        if not columns or {k for k in sample if re.fullmatch(r"e\d+", k)} != columns:
            raise ValueError("Missing or inconsistent sensor columns")
        stamps.append(stamp.astimezone(AEST))
    if not timedelta(minutes=-2) <= now - stamps[0] <= timedelta(minutes=30):
        raise ValueError(f"Stale or future gauge interval {stamps[0].isoformat()}")
    rows, seen = [], set()
    for sensor in gauges:
        label, key = sensor["location_name"], sensor["sensor_id"]
        unit, kind = sensor["unit_of_measure"], sensor["sensor_type"]
        lon, lat = sensor["longitude"], sensor["latitude"]
        if (not re.fullmatch(r"E\d+", key) or key.lower() in seen or not isinstance(label, str)
                or not label.strip() or "\ufffd" in label or kind not in UNITS or UNITS[kind] != unit
                or not 151 <= lon <= 154 or not -29 <= lat <= -26):
            raise ValueError("Invalid gauge identifier, name, unit or location")
        seen.add(key.lower())
        values = [reading(sample.get(key.lower()), kind) for sample in samples]
        index = next((i for i, value in enumerate(values) if value is not None), None)
        reason = "sensor column absent" if key.lower() not in columns else "no numeric reading in window"
        rows.append(dict(sensor_id=key, location=label, sensor_type=kind, unit=unit,
                         latitude=lat, longitude=lon, value=values[index] if index is not None else None,
                         measured=stamps[index].isoformat() if index is not None else None,
                         missing_reason=reason if index is None else None))
    if columns - seen:
        raise ValueError("Sensor columns missing from council directory")
    return stamps, rows


def fetch(url):
    return nzfetch.fetch_json(url, timeout=12, max_bytes=500000, allowed_hosts={"data.brisbane.qld.gov.au"})


def lookup(args):
    metadata = fetch(SENSORS)
    observations = fetch(SOURCE)
    try:
        stamps, rows = parse_feed(metadata, observations, datetime.now(timezone.utc))
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("Unexpected Brisbane telemetry schema") from exc
    selected = rows
    if args.sensor is not None:
        selected = [r for r in rows if r["sensor_id"] == args.sensor.strip().upper()]
    if args.place is not None:
        query = args.place.strip().casefold()
        selected = [r for r in selected if query and query in r["location"].casefold()]
    if args.bbox:
        west, south, east, north = args.bbox
        selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    if not selected:
        raise InputError("No matching council gauge. Omit filters to list sensors.")
    meta = provenance(SOURCE, PUBLISHER, licence="CC BY 4.0", latest_data=stamps[0].isoformat())
    meta.update(directory_url=SENSORS, time_zone="AEST (UTC+10)", sensors=len(rows), returned=len(selected),
                unknown=sum(r["value"] is None for r in selected), intervals_total=observations["total_count"],
                intervals_read=len(stamps), window_start=stamps[-1].isoformat(), partial=True,
                paging_complete=len(stamps) == observations["total_count"], directory_complete=True,
                warning=NOTICE, attribution=CREDIT)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sensor", help="exact council sensor ID")
    parser.add_argument("--place", help="substring of location name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format=json" in argv or "--format=geojson" in argv or any(
        pair in (("--format", "geojson"), ("--format", "json")) for pair in zip(argv, argv[1:]))
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence="CC BY 4.0"),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"Intervals {meta['window_start']} to {meta['latest_data']} AEST | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['sensors']} gauges, {meta['unknown']} unknown, "
              f"latest {meta['intervals_read']}/{meta['intervals_total']} intervals")
        print(NOTICE, CREDIT, SOURCE, SENSORS, sep="\n")
        for r in payload["results"]:
            value = (f"unknown ({r['missing_reason']})" if r["value"] is None
                     else f"{r['value']} {r['unit']} at {r['measured']}")
            print(f"{r['sensor_id']} | {r['location']} | {r['sensor_type']} | {value}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
