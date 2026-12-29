#!/usr/bin/env python3
"""Read NOAA's latest one-degree OVATION aurora grid around Australia and New Zealand."""
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://services.swpc.noaa.gov/json/ovation_aurora_latest.json"
OWNER = "NOAA Space Weather Prediction Center"
CREDIT = "NOAA/NWS public domain unless otherwise marked. Selected grid points, longitudes normalised."
NOTE = ("Raw model field Aurora, units unspecified. Local visibility is unknown. "
        "Zero at this grid point does not rule out visible aurora elsewhere in the sky.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def in_region(lon, lat):
    return (110 <= lon <= 180 or -180 <= lon <= -175) and -57 <= lat <= -10


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    add_spatial_arguments(parser)
    parser.add_argument("--point", nargs=2, type=float, metavar=("LON", "LAT"),
                        help="round longitude and latitude to the nearest grid coordinate")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if bool(args.point) == bool(args.bbox):
        raise InputError("Supply exactly one of --point LON LAT or --bbox W,S,E,N")
    if args.point:
        if not in_region(*args.point):
            raise InputError("Point outside the Australian and New Zealand grid window")
    else:
        w, s, e, n = args.bbox
        if not in_region(w, s) or not in_region(e, n) or max(e - w, n - s) > 10:
            raise InputError("Supply a regional box up to 10 degrees on each side")
        if math.ceil(w) > e or math.ceil(s) > n:
            raise InputError("Box contains no integer-degree grid point. Enlarge it or use --point.")
    return args


def instant(label):
    return datetime.strptime(label, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def select(data, args, now):
    if "error" in data or data["type"] != "MultiPoint" or data["Data Format"] != "[Longitude, Latitude, Aurora]":
        raise ValueError("Unexpected NOAA grid format")
    observed = instant(data["Observation Time"])
    forecast = instant(data["Forecast Time"])
    if now - observed < timedelta(minutes=-2) or not timedelta(0) <= forecast - observed <= timedelta(hours=2):
        raise ValueError("Inconsistent observation and forecast times")
    stale = now - observed > timedelta(minutes=30) or forecast < now - timedelta(minutes=15)
    points = data["coordinates"]
    if not isinstance(points, list) or len(points) != 360 * 181:
        raise ValueError("Incomplete global one-degree grid")
    if args.point:
        w, s = (math.floor(v + 0.5) for v in args.point)
        e, n = w, s
    else:
        w, s, e, n = args.bbox
    total = (math.floor(e) - math.ceil(w) + 1) * (math.floor(n) - math.ceil(s) + 1)
    seen = set()
    rows, skipped = [], []
    for pos, point in enumerate(points, 1):
        if not isinstance(point, list) or len(point) < 2:
            skipped.append(f"grid row {pos} (missing coordinates)")
            continue
        x, y = point[:2]
        if type(x) is not int or type(y) is not int or not 0 <= x < 360 or not -90 <= y <= 90:
            skipped.append(f"grid row {pos} (invalid coordinates)")
            continue
        if (x, y) in seen:
            raise ValueError("Repeated NOAA grid point")
        seen.add((x, y))
        lon = x - 360 if x > 180 or (x == 180 and w < 0) else x
        if len(point) != 3 or type(point[2]) is not int or not 0 <= point[2] <= 100:
            skipped.append(f"grid row {pos} ({lon}, {y}, invalid Aurora)")
            continue
        if w <= lon <= e and s <= y <= n:
            rows.append(dict(longitude=lon, latitude=y, aurora=point[2]))
    if not rows:
        raise ValueError("No verifiable grid point at requested coordinates")
    meta = provenance(URL, OWNER, licence=CREDIT, latest_data=data["Observation Time"])
    meta.update(observation_time=data["Observation Time"], forecast_time=data["Forecast Time"],
                point=args.point, bbox=args.bbox, total=total, returned=len(rows), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                warning=NOTE + (" Forecast time has passed." if forecast < now else ""), source_grid_points=len(points))
    if skipped:
        meta["warning"] += f" Partial global grid. Returned {len(rows)} of {total} requested points."
    if stale:
        meta["warning"] += " Old forecast. Current aurora conditions unknown."
    if args.format == "geojson":
        return geojson_envelope([
            dict(type="Feature", properties=dict(aurora=r["aurora"]),
                 geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
            for r in rows], meta)
    return result_envelope(rows, meta)


def query(argv):
    try:
        args = arguments(argv)
        body, _, final = nzfetch.fetch_bytes(URL, timeout=12, max_bytes=2000000,
                                             allowed_hosts={"services.swpc.noaa.gov"},
                                             accept="application/json,*/*", expect_json=True)
        if final.partition("#")[0].rstrip("/") != URL:
            raise ValueError("Redirect changed the requested NOAA grid")
        data = json.loads(body.decode("utf-8-sig"))
        return select(data, args, datetime.now(timezone.utc))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message = "Cannot verify OVATION forecast" if code == 6 else "network error"
        return error_envelope(code, f"{message}: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify OVATION forecast: {exc}", provenance(URL, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("NOAA OVATION | observed {observation_time} | forecast {forecast_time} | {total} points".format(**meta))
        print(meta["warning"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"])
        print("Longitude | Latitude | Aurora")
        for r in data["results"]:
            print(r["longitude"], r["latitude"], r["aurora"], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
