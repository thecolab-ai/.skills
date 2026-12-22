#!/usr/bin/env python3
"""List satellite heat detections over New Zealand from NASA FIRMS (no key needed)."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import pathlib
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402

HOST = "firms.modaps.eosdis.nasa.gov"
BASE = f"https://{HOST}/data/active_fire"
PUBLISHER = "NASA LANCE FIRMS"
LICENCE = ("NASA open data: free and open, no use constraints. Credit NASA LANCE FIRMS and pass on its disclaimer "
           "(www.earthdata.nasa.gov/data/projects/lance)")
NOTICE = ("Each row is heat seen by a satellite, not a confirmed fire. It can be a permitted burn, a factory, a steel mill or a "
          "false alarm. The position is the centre of a pixel 375 m wide (1 km for MODIS). Satellites pass a few times a day and "
          "cannot see through thick cloud, so no detections does not mean no fire. In an emergency call 111.")
# name -> (path, brightness columns)
SATELLITES = {
    "noaa-20": ("noaa-20-viirs-c2/csv/J1_VIIRS_C2", ("bright_ti4", "bright_ti5")),
    "noaa-21": ("noaa-21-viirs-c2/csv/J2_VIIRS_C2", ("bright_ti4", "bright_ti5")),
    "modis": ("modis-c6.1/csv/MODIS_C6_1", ("brightness", "bright_t31")),
}
DEFAULT_SATELLITES = ("noaa-20", "noaa-21")
COLUMNS = ("latitude", "longitude", "acq_date", "acq_time", "satellite", "confidence", "frp", "daynight")
NZ_BOX = (166.0, -47.5, 179.0, -34.0)
# The Australia and New Zealand files stop at 180 degrees east.
FILE_EAST_EDGE = 180.0
EARTH_RADIUS_KM = 6371.0
# The Australia and New Zealand file normally has new detections every day.
STALE_AFTER = timedelta(hours=36)
WINDOWS = {"24h": timedelta(hours=24), "48h": timedelta(hours=48), "7d": timedelta(days=7)}


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None, *, meta: dict[str, Any] | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after
        self.meta = meta or {}


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def source_url(satellite: str, window: str) -> str:
    return f"{BASE}/{SATELLITES[satellite][0]}_Australia_NewZealand_{window}.csv"


def number(value: str, low: float, high: float, name: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise SkillError(6, f"FIRMS file has a non-numeric {name}: {value!r}") from exc
    if not math.isfinite(parsed) or not low <= parsed <= high:
        raise SkillError(6, f"FIRMS file has an impossible {name}: {value!r}")
    return parsed


def parse(text: str, satellite: str) -> list[dict[str, Any]]:
    """Parse one FIRMS file. A header with no rows is valid here; the caller decides what it means."""
    reader = csv.DictReader(io.StringIO(text))
    bright = SATELLITES[satellite][1][0]
    missing = {*COLUMNS, bright} - set(reader.fieldnames or [])
    if missing:
        raise SkillError(6, f"FIRMS {satellite} file has changed; missing columns: {', '.join(sorted(missing))}")
    rows = []
    for row in reader:
        if None in row or any(row[name] in (None, "") for name in (*COLUMNS, bright)):
            raise SkillError(6, f"FIRMS {satellite} file has a broken or cut-off row")
        try:
            seen = datetime.strptime(f"{row['acq_date']} {int(row['acq_time']):04d}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise SkillError(6, f"FIRMS file has a bad time: {row['acq_date']} {row['acq_time']}") from exc
        rows.append({
            "detected_at": seen.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "latitude": number(row["latitude"], -90, 90, "latitude"),
            "longitude": number(row["longitude"], -180, 180, "longitude"),
            "satellite": satellite,
            # VIIRS: low, nominal or high. MODIS: 0 to 100.
            "confidence": row["confidence"],
            "fire_radiative_power_mw": number(row["frp"], -1e6, 1e6, "fire radiative power"),
            "brightness_kelvin": number(row[bright], 0, 2000, "brightness"),
            "day_or_night": {"D": "day", "N": "night"}.get(row["daynight"], row["daynight"]),
        })
    return rows


def load(satellite: str, window: str, now: datetime) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return one satellite's rows for the whole file, refusing an empty or stale one."""
    url = source_url(satellite, window)
    try:
        text = nzfetch.fetch_text(url, timeout=60, accept="text/csv,*/*", allowed_hosts=[HOST])
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate_limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc}", exc.retry_after) from exc
    try:
        rows = parse(text, satellite)
    except SkillError as exc:
        exc.retry_after = nzfetch.earlier_wait()
        raise
    if not rows:
        raise SkillError(5, "the file is empty for all of Australia and New Zealand, so this satellite's feed is probably down")
    newest = max(row["detected_at"] for row in rows)
    age = now - datetime.strptime(newest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    # A file with nothing from the period asked about can't show that the period was clear.
    if age > min(STALE_AFTER, WINDOWS[window]):
        raise SkillError(5, f"the feed is out of date: its newest detection anywhere in Australia or New Zealand is {newest}")
    return rows, {"satellite": satellite, "source_url": url, "newest_detection_in_file": newest,
                  "oldest_detection_in_file": min(row["detected_at"] for row in rows), "rows_in_file": len(rows)}


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a, b = math.radians(lat1), math.radians(lat2)
    half = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(half))


def crosses_file_edge(lat: float, lon: float, radius_km: float) -> bool:
    """True when a search circle reaches east of 180 degrees, past the file's coverage."""
    reach = math.sin(radius_km / EARTH_RADIUS_KM) / math.cos(math.radians(lat))
    return reach >= 1 or lon + math.degrees(math.asin(reach)) > FILE_EAST_EDGE


def inside(row: dict[str, Any], box: tuple[float, float, float, float]) -> bool:
    return box[0] <= row["longitude"] <= box[2] and box[1] <= row["latitude"] <= box[3]


def cmd_detections(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    near = args.lat is not None or args.lon is not None
    if near and (args.lat is None or args.lon is None):
        raise SkillError(2, "--lat and --lon must be given together")
    if near and args.bbox:
        raise SkillError(2, "use either --lat/--lon or --bbox, not both")
    if args.radius_km is not None and not near:
        raise SkillError(2, "--radius-km needs --lat and --lon")
    if near and not inside({"latitude": args.lat, "longitude": args.lon}, NZ_BOX):
        raise SkillError(2, "the point is outside the area covered: mainland New Zealand, 166 to 179 E and 34 to 47.5 S")
    if args.bbox and not (NZ_BOX[0] <= args.bbox[0] and NZ_BOX[1] <= args.bbox[1] and args.bbox[2] <= NZ_BOX[2] and args.bbox[3] <= NZ_BOX[3]):
        raise SkillError(2, "--bbox goes outside the area covered: 166,-47.5,179,-34")
    radius = args.radius_km if args.radius_km is not None else 25.0
    wanted = list(dict.fromkeys(args.satellite or DEFAULT_SATELLITES))
    now = datetime.now(timezone.utc)
    rows, files, failures = [], [], []
    for satellite in wanted:
        try:
            found, info = load(satellite, args.window, now)
        except SkillError as exc:
            failures.append((satellite, exc))
            continue
        rows += found
        files.append(info)
    failed = [{"satellite": satellite, "source_url": source_url(satellite, args.window), **describe(exc)}
              for satellite, exc in ranked(failures)]
    if not files:
        code, message, retry_after = combine(failures)
        raise SkillError(code, f"no usable satellite file: {message}", retry_after, meta={"source_url": failed[0]["source_url"], "satellites_not_checked": failed})
    if near:
        # The file covers Australia and New Zealand, so only the circle limits a point
        # search: a detection just past the national box is still within the radius.
        # Compare the exact distance; round only what is shown.
        for row in rows:
            row["distance_km"] = distance_km(args.lat, args.lon, row["latitude"], row["longitude"])
        rows = [{**row, "distance_km": round(row["distance_km"], 1)} for row in rows if row["distance_km"] <= radius]
    else:
        rows = [row for row in rows if inside(row, args.bbox or NZ_BOX)]
    past_edge = near and crosses_file_edge(args.lat, args.lon, radius)
    rows.sort(key=lambda row: row["detected_at"], reverse=True)
    shown = rows[:args.limit]
    area = (f"within {radius:g} km of {args.lat}, {args.lon}" if near else f"in the box {','.join(f'{v:g}' for v in args.bbox)}" if args.bbox
            else "over mainland New Zealand and nearby sea")
    meta = {"source_url": files[0]["source_url"], "latest_data": max(info["newest_detection_in_file"] for info in files), "area": area,
            "window": args.window, "detections_total": len(rows), "detections_shown": len(shown), "partial": bool(failed) or past_edge,
            "satellites_checked": files, "satellites_not_checked": failed, "notice": NOTICE}
    lines = [f"{len(rows)} satellite heat detections {area}, {args.window} files" + (f" (showing {len(shown)})" if len(shown) < len(rows) else "")]
    for row in shown:
        lines.append(f"- {row['detected_at']} at {row['latitude']}, {row['longitude']}" + (f", {row['distance_km']} km away" if near else "")
                     + f": {row['satellite']}, confidence {row['confidence']}, {row['fire_radiative_power_mw']:g} MW, {row['day_or_night']}")
    for info in files:
        lines.append(f"{info['satellite']}: Australia and New Zealand file runs from {info['oldest_detection_in_file']} to {info['newest_detection_in_file']}. {info['source_url']}")
    lines += [f"PARTIAL: {gap['satellite']} not checked: {with_wait(gap)}" for gap in failed]
    if past_edge:
        note = "the search circle reaches east of 180 degrees, which the Australia and New Zealand file does not cover"
        meta["area_not_covered"] = note
        lines.append(f"PARTIAL: {note}")
    return shown, meta, [*lines, NOTICE]


def finite(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(raw)
    return value


def bounded(low: float, high: float, kind: type):
    def convert(raw: str):
        try:
            value = kind(raw)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"{raw!r} is not a number") from exc
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be between {low:g} and {high:g}")
        return value
    return convert


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Satellite heat detections over New Zealand (not confirmed fires)")
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("detections", help="list heat detections near a point, in a box, or nationwide")
    command.add_argument("--lat", type=finite, help="WGS84 latitude")
    command.add_argument("--lon", type=finite, help="WGS84 longitude")
    command.add_argument("--radius-km", type=bounded(0.5, 500, float), help="search radius (default 25)")
    command.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat", help="WGS84 box")
    command.add_argument("--window", choices=tuple(WINDOWS), default="24h", help="which FIRMS file to read (default 24h)")
    command.add_argument("--satellite", action="append", choices=list(SATELLITES), help="repeat for more than one (default noaa-20 and noaa-21)")
    command.add_argument("--limit", type=bounded(1, 5000, int), default=50, help="rows to show, newest first (default 50)")
    command.add_argument("--format", choices=("json", "geojson"), help="geojson gives a FeatureCollection")
    command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    command.set_defaults(func=cmd_detections)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.startswith("--format") for arg in argv)
    try:
        args = build_parser().parse_args(argv)
        results, details, lines = args.func(args)
    except SkillError as exc:
        if machine:
            meta = {**provenance(source_url("noaa-20", "24h"), PUBLISHER, licence=LICENCE), **exc.meta}
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-fire-hotspots: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.code
    meta = provenance(details.pop("source_url"), PUBLISHER, licence=LICENCE, latest_data=details.pop("latest_data"))
    meta.update(details)
    if args.format == "geojson":
        features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]},
                     "properties": {key: value for key, value in row.items() if key not in ("latitude", "longitude")}} for row in results]
        print(json.dumps(geojson_envelope(features, meta), indent=2, ensure_ascii=False))
    elif machine:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
    else:
        print("\n".join([*lines, f"Retrieved {meta['retrieved_at']}. Times are UTC.", f"Source: {PUBLISHER}. Terms: {LICENCE}"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
