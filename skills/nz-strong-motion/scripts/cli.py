#!/usr/bin/env python3
"""Shaking recorded by GeoNet strong-motion stations in one earthquake."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime

import common
from common import Answer, InputError, NotPublished, SchemaError, fold, nzfetch
import empty_page
from provenance import add_spatial_arguments

HOST = "api.geonet.org.nz"
API = f"https://{HOST}"
OWNER = "GeoNet (GNS Science)"
LICENCE = "CC BY 3.0 NZ, credit GeoNet and its sponsors"
VALUES = {"pga_h": "pga_horizontal_percent_g", "pga_v": "pga_vertical_percent_g",
          "pgv_h": "pgv_horizontal_cm_per_s", "pgv_v": "pgv_vertical_cm_per_s"}
SORTS = {"pga": "pga_horizontal_percent_g", "pgv": "pgv_horizontal_cm_per_s", "mmi": "mmi", "distance": "distance_km"}


def fetch(path: str) -> object | None:
    """The decoded reply, or None for GeoNet's empty 'no product' answer (HTTP 204)."""
    body, _kind, _final = nzfetch.fetch_bytes(API + path, timeout=15, allowed_hosts={HOST}, same_page=True, accept="application/json,*/*", expect_json=True)
    if not body.strip():
        return None
    try:
        return empty_page.no_error(json.loads(body))
    except ValueError as exc:
        raise SchemaError(f"invalid response for {path}: {exc}") from exc


def features(data: object, what: str) -> list:
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise SchemaError(f"the {what} reply has no feature list")
    return data["features"]


def quake(item: object) -> dict:
    """One earthquake in this skill's terms."""
    try:
        props, (lon, lat) = item["properties"], item["geometry"]["coordinates"][:2]
        when = datetime.fromisoformat(props["time"].replace("Z", "+00:00"))
        return {"public_id": props["publicID"], "time_utc": props["time"], "time_nz": common.nz_text(when),
                "magnitude": round(common.number(props["magnitude"], "magnitude"), 1), "depth_km": round(common.number(props["depth"], "depth"), 1),
                "locality": props["locality"], "quality": props["quality"], "latitude": round(lat, 4), "longitude": round(lon, 4),
                "geonet_page": f"www.geonet.org.nz/earthquake/{props['publicID']}"}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SchemaError(f"earthquake record is not readable: {exc}") from exc


def station(item: object) -> dict:
    try:
        props, (lon, lat) = item["properties"], item["geometry"]["coordinates"][:2]
        row = {"station": props["station"], "name": props["name"], "network": props.get("network"), "location": props.get("location"),
               "mmi": common.number(props.get("mmi"), "mmi"), "distance_km": common.number(props.get("distance"), "distance")}
        if not isinstance(row["station"], str) or not isinstance(row["name"], str):
            raise SchemaError("no station code or name")
        for key, name in VALUES.items():
            row[name] = common.number(props.get(key), key)
            if row[name] is not None and row[name] < 0:
                raise SchemaError(f"{key} is negative")
        if all(row[name] is None for name in VALUES.values()):
            raise SchemaError("no measurement at all")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise SchemaError("impossible coordinates")
        return {**row, "latitude": lat, "longitude": lon}
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise SchemaError(f"unreadable record: {exc}") from exc


def event_answer(args: argparse.Namespace) -> Answer:
    if not re.fullmatch(r"\d{4}p\d{6}|\d{5,8}", args.public_id):
        raise InputError("a GeoNet public ID looks like 2016p858000 (or 3468575 for older events). Use recent to find one")
    path = f"/intensity/strong/processed/{args.public_id}"
    warnings, detail = [], None
    found = features(fetch(f"/quake/{args.public_id}"), "earthquake")
    if not found:
        raise InputError(f"GeoNet has no earthquake with the public ID {args.public_id}")
    try:
        detail = quake(found[0])
    except SchemaError as exc:
        warnings.append(f"The earthquake's own details could not be read: {exc}")
    if detail and detail["public_id"] != args.public_id:
        raise SchemaError("the earthquake details belong to a different event")
    withdrawn = bool(detail and detail["quality"] == "deleted")
    data = fetch(path)
    if data is None:
        about = f"M{detail['magnitude']} {detail['locality']}, {detail['time_nz']}" if detail else args.public_id
        raise NotPublished(f"GeoNet has published no station measurements for {args.public_id} ({about}). "
                           + ("GeoNet has withdrawn this event. " if withdrawn else "")
                           + "That does not mean there was no shaking.")
    items = features(data, "strong-motion")
    product = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    if product.get("event_id") not in (None, args.public_id):
        raise SchemaError(f"asked for {args.public_id} but got {product.get('event_id')}")
    rows, skipped = [], []
    for item in items:
        try:
            rows.append(station(item))
        except SchemaError as exc:
            name = item.get("id") if isinstance(item, dict) else None
            skipped.append(f"station {name or 'without an id'}: {exc}")
    if not rows:
        if items:
            raise SchemaError("no station record could be read")
        raise NotPublished(f"GeoNet's product for {args.public_id} lists no stations")
    total = len(rows)
    if args.station:
        wanted = common.needle(args.station, "--station")
        exact = [r for r in rows if fold(r["station"]) == wanted]
        rows = exact or [r for r in rows if wanted in fold(r["name"])]
    if args.bbox:
        west, south, east, north = args.bbox
        rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    if not rows:
        warnings.append(f"None of the {total} stations with measurements match. Names are stations, not every town: try --bbox around the place.")
    key = SORTS[args.sort]
    rows.sort(key=lambda r: (r[key] is None, r[key] if args.sort == "distance" else -(r[key] or 0), r["station"]))
    matching = len(rows)
    if withdrawn:
        warnings.append("GeoNet has withdrawn this event (quality deleted).")
    elif detail and detail["quality"] != "best":
        warnings.append(f"GeoNet marks this event {detail['quality']}, so figures can still change.")
    if matching > args.limit:
        warnings.append(f"Showing {args.limit} of {matching} stations, by {args.sort}. Raise --limit for the rest.")
    extra = {"earthquake": detail, "product_metadata": product, "stations_measured": total, "matching_stations": matching,
             "truncated": matching > args.limit, "units": {"pga": "percent of gravity (%g)", "pgv": "cm/s", "distance": "km"}}
    return Answer(rows[:args.limit], API + path, detail["time_utc"] if detail else None, extra=extra, skipped=skipped, warnings=warnings,
                  partial=detail is None)


def recent_answer(args: argparse.Namespace) -> Answer:
    items = features(fetch("/quake?MMI=3"), "recent earthquake")
    if not items:
        return Answer([], f"{API}/quake?MMI=3", None, warnings=["GeoNet's recent list is empty."],
                      extra={"matching_quakes": 0, "truncated": False, "withdrawn_left_out": 0})
    rows, skipped, withdrawn = [], [], 0
    for item in items:
        try:
            row = quake(item)
            row["magnitude"] = item["properties"]["magnitude"]
            rows.append(row)
        except SchemaError as exc:
            skipped.append(str(exc))
    if not rows:
        raise SchemaError("no recent earthquake could be read")
    oldest = min(r["time_nz"] for r in rows)
    withdrawn = sum(r["quality"] == "deleted" for r in rows)
    rows = [r for r in rows if r["quality"] != "deleted" and r["magnitude"] >= args.min_mag]
    rows.sort(key=lambda r: r["time_utc"], reverse=True)
    matching = len(rows)
    rows = rows[:args.limit]
    warnings = [f"The list covers GeoNet's {len(items)} newest possibly felt quakes, back to {oldest[:10]}."]
    unknown = 0
    for row in rows:
        row["magnitude"] = round(row["magnitude"], 1)
        try:
            data = fetch(f"/intensity/strong/processed/{row['public_id']}")
            count = len(features(data, "strong-motion")) if data is not None else 0
            if data and isinstance(data.get("metadata"), dict) and data["metadata"].get("event_id") not in (None, row["public_id"]):
                raise SchemaError("the station product belongs to a different event")
            row["stations"] = count
            row["measurements_published"] = count > 0
        except (nzfetch.FetchError, SchemaError):
            row["measurements_published"] = row["stations"] = None
            unknown += 1
    if unknown:
        warnings.append(f"Could not check measurements for {unknown} quakes: measurements_published is null there.")
    if matching > args.limit:
        warnings.append(f"Showing the newest {args.limit} of {matching} quakes of magnitude {args.min_mag} and up.")
    if not rows:
        warnings.append(f"No quake of magnitude {args.min_mag} or more in that list.")
    return Answer(rows, f"{API}/quake?MMI=3", max((r["time_utc"] for r in rows), default=None), warnings=warnings, skipped=skipped, partial=bool(unknown),
                  extra={"matching_quakes": matching, "truncated": matching > args.limit, "withdrawn_left_out": withdrawn})


def answer(args: argparse.Namespace) -> Answer:
    return event_answer(args) if args.command == "event" else recent_answer(args)


def show(value: float | None, unit: str) -> str:
    return "no value" if value is None else f"{value:.3g} {unit}"


def lines(args: argparse.Namespace, got: Answer) -> list[str]:
    if args.command == "recent":
        return [f"{r['public_id']}  M{r['magnitude']}  {r['time_nz']}  {r['locality']}  depth {r['depth_km']} km  "
                + {True: f"measurements from {r['stations']} stations", False: "no station measurements", None: "measurements not checked"}[r["measurements_published"]]
                for r in got.results]
    quake_ = got.extra["earthquake"]
    head = [f"M{quake_['magnitude']} {quake_['locality']}, {quake_['time_nz']} (NZ time), depth {quake_['depth_km']} km, quality {quake_['quality']}"] if quake_ else []
    return head + [f"{r['station']} {r['name']} ({show(r['distance_km'], 'km')}): MMI {r['mmi']}, "
                   f"horizontal {show(r['pga_horizontal_percent_g'], '%g')} and {show(r['pgv_horizontal_cm_per_s'], 'cm/s')}, "
                   f"vertical {show(r['pga_vertical_percent_g'], '%g')} and {show(r['pgv_vertical_cm_per_s'], 'cm/s')}" for r in got.results]


def count(text: str) -> int:
    if not text.isdigit() or not 1 <= int(text) <= 1000:
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 1000")
    return int(text)


def few(text: str) -> int:
    if count(text) > 20:
        raise argparse.ArgumentTypeError("must be at most 20, because each quake is checked separately")
    return int(text)


def magnitude(text: str) -> float:
    if not re.fullmatch(r"\d(\.\d+)?|10", text):
        raise argparse.ArgumentTypeError("must be a magnitude from 0 to 10")
    return float(text)


def parser() -> argparse.ArgumentParser:
    top = common.Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    event = sub.add_parser("event", help="station measurements for one earthquake")
    event.add_argument("public_id", help="GeoNet public ID, for example 2016p858000")
    event.add_argument("--station", help="station code, or part of a station name")
    event.add_argument("--sort", choices=sorted(SORTS), default="pga")
    event.add_argument("--limit", type=count, default=25)
    add_spatial_arguments(event)
    recent = sub.add_parser("recent", help="recent quakes and whether they have station measurements")
    recent.add_argument("--min-mag", type=magnitude, default=4.0)
    recent.add_argument("--limit", type=few, default=8)
    for one in (event, recent):
        one.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv: list[str] | None = None) -> int:
    return common.run(argv, parser, answer, lines, source_url=API + "/", publisher=OWNER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
