#!/usr/bin/env python3
"""Read the seven-day Australian earthquake layer from Earthquakes@GA."""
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

SOURCE = ("https://earthquakes.ga.gov.au/geoserver/earthquakes/wfs?service=WFS&version=2.0.0"
          "&request=GetFeature&typeNames=earthquakes:earthquakes_seven_days_rounded_magnitudes"
          "&outputFormat=application/json&count=250&CQL_FILTER=located_in_australia=%27Y%27")
PUBLISHER = "Geoscience Australia"
LICENCE = "CC BY 4.0 for covered GA material"
NOTICE = ("GA Australian listings only. Locations, depths and magnitudes may be revised. "
          "An empty selection does not rule out shaking or unreported events.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Missing UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Missing or non-finite earthquake value")
    return value


def event(feature, generated):
    p = feature["properties"]
    geometry = feature["geometry"]
    if (feature["type"] != "Feature" or geometry["type"] != "Point" or p["located_in_australia"] != "Y"
            or p["display_flag"] != "Y" or not re.fullmatch(r"[a-zA-Z0-9_-]+", p["event_id"])):
        raise ValueError("Unexpected event, location or display flag")
    lon, lat = map(number, geometry["coordinates"])
    if (not (-180 <= lon <= 180 and -90 <= lat <= 90)
            or abs(lon - number(p["longitude"])) > 1e-5 or abs(lat - number(p["latitude"])) > 1e-5):
        raise ValueError("Epicentre and coordinates disagree")
    origin = timestamp(p["origin_time"])
    if not timedelta(0) <= generated - origin <= timedelta(days=7, minutes=5):
        raise ValueError("Event outside seven-day layer")
    for key in ("preferred_magnitude_type", "description", "evaluation_status", "source"):
        if not isinstance(p[key], str) or not p[key].strip():
            raise ValueError(f"Missing event {key}")
    uncertainty = p.get("depth_uncertainty")
    if uncertainty is not None and number(uncertainty) < 0:
        raise ValueError("Invalid depth uncertainty")
    return dict(event_id=p["event_id"], origin_time=p["origin_time"], description=p["description"],
                magnitude=number(p["preferred_magnitude"]), magnitude_type=p["preferred_magnitude_type"],
                depth_km=number(p["depth"]), depth_uncertainty_km=uncertainty, longitude=lon, latitude=lat,
                evaluation_status=p["evaluation_status"], source=p["source"],
                url="https://earthquakes.ga.gov.au/event/" + p["event_id"])


def parse(data, now):
    if (data["type"] != "FeatureCollection" or data["crs"]["properties"]["name"] != "urn:ogc:def:crs:EPSG::4326"
            or not isinstance(data["features"], list)):
        raise ValueError("Unexpected GA feature collection or coordinate system")
    features = data["features"]
    if (not 1 <= len(features) <= 250 or any(type(data[k]) is not int or data[k] != len(features)
                                            for k in ("totalFeatures", "numberMatched", "numberReturned"))
            or any(link.get("rel") == "next" for link in data.get("links", []))):
        raise ValueError("Empty or incomplete Australian earthquake layer. Cannot verify all events.")
    generated = timestamp(data["timeStamp"])
    if not timedelta(minutes=-2) <= now - generated <= timedelta(minutes=30):
        raise ValueError(f"Stale or future WFS response {data['timeStamp']}")
    rows = [event(f, generated) for f in features]
    if len({r["event_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate GA event ID")
    return sorted(rows, key=lambda row: timestamp(row["origin_time"]), reverse=True)


def lookup(args):
    if not math.isfinite(args.min_magnitude) or not -10 <= args.min_magnitude <= 10:
        raise InputError("Expected finite --min-magnitude between -10 and 10")
    data = nzfetch.fetch_json(SOURCE, timeout=10, max_bytes=2000000, allowed_hosts={"earthquakes.ga.gov.au"})
    now = datetime.now(timezone.utc)
    rows = parse(data, now)
    selected = [r for r in rows if r["magnitude"] >= args.min_magnitude]
    if args.bbox:
        west, south, east, north = args.bbox
        selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    meta = provenance(SOURCE, PUBLISHER, licence=LICENCE, latest_data=rows[0]["origin_time"])
    meta.update(feed_total=len(rows), returned=len(selected), paging_complete=True, generated_at=data["timeStamp"],
                warning=NOTICE, attribution=f"© Commonwealth of Australia (Geoscience Australia) {now.year}")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--min-magnitude", type=float, default=-10, help="inclusive GA rounded magnitude")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv)
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "Earthquake lookup: ") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(meta["attribution"], SOURCE, sep="\n")
        print(f"Generated {meta['generated_at']} | retrieved {meta['retrieved_at']} | newest origin {meta['latest_data']}")
        print(f"{meta['returned']} of {meta['feed_total']} events in full seven-day layer. {NOTICE}")
        for row in payload["results"]:
            print(f"{row['origin_time']}  {row['magnitude']} {row['magnitude_type']}  {row['description']}  "
                  f"depth {row['depth_km']:.2f} km  {row['evaluation_status']}  {row['url']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
