#!/usr/bin/env python3
"""Find which Waikato (BUSIT) bus routes pass a place, and which stop there."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import re
import unicodedata

import arcgis
from provenance import parse_bbox, provenance, result_envelope
import runner
from runner import InputError

ROOT = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/"
OWNER = "Waikato Regional Council"
LICENCE = "CC BY 4.0. Attribute Waikato Regional Council."
LINE_FIELDS = ["ROUTE_ID", "SHAPE_ID", "ROUTE_NAME", "TRIP_HEADSIGN_NAME", "LAST_UPDATED"]
STOPS = arcgis.Layer(ROOT + "WDP_BUS_STOP/FeatureServer/0", "b268f67139904eb1a9f1409222019f60",
                     ["STOP_ID", "STOP_NAME", "ROUTE_ID", "ROUTE_NAME"])
LINES = {"Hamilton": arcgis.Layer(ROOT + "WDP_BUS_ROUTE_TRIPS_HAMILTON/FeatureServer/0", "0925f4d3cbd741e1aed7cc028f861f4b", LINE_FIELDS),
         "regional": arcgis.Layer(ROOT + "WDP_BUS_ROUTE_TRIPS_REGIONAL/FeatureServer/0", "7c76b08732e844788af9bb26cb51219d", LINE_FIELDS)}
REGION = (174.0, -40.0, 177.0, -36.0)


def repair(label):
    """Undo macrons published as two wrong characters, so P\u00c5\u008dkeno reads P\u014dkeno. Leaves other labels alone."""
    label = arcgis.text(label)
    if label is None:
        raise ValueError("a name is missing")
    if label.isascii():
        return label
    try:
        raw = b"".join(c.encode("cp1252", "ignore") or c.encode("latin-1") for c in label)
        return raw.decode("utf-8")
    except UnicodeError:
        return label


def fold(value):
    value = unicodedata.normalize("NFKD", value).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in value if not unicodedata.combining(c))).split())


def identity(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("an identifier is missing")
    return value.strip()


def stop(feature):
    data = feature["attributes"]
    lon, lat = arcgis.point(feature)
    return {"route_id": identity(data["ROUTE_ID"]), "route_name": repair(data["ROUTE_NAME"]),
            "stop": {"stop_id": identity(data["STOP_ID"]), "stop_name": repair(data["STOP_NAME"]), "lon": lon, "lat": lat}}


def line(network):
    def parse(feature):
        data = feature["attributes"]
        return {"route_id": identity(data["ROUTE_ID"]), "route_name": repair(data["ROUTE_NAME"]), "network": network,
                "shape_id": identity(data["SHAPE_ID"]), "sign": repair(data["TRIP_HEADSIGN_NAME"]),
                "updated": arcgis.day(data["LAST_UPDATED"])}
    return parse


def source():
    return provenance(STOPS.url, OWNER, licence=LICENCE)


def network_lines(where, skipped, **area):
    rows = []
    for name, layer in LINES.items():
        found, bad = arcgis.read(layer.rows(where, shapes=False, **area), layer.key, line(name), alone=False)
        rows += found
        skipped += [dict(item, layer=f"{name} routes") for item in bad]
    return rows


def describe(skipped):
    """Check all three layers and date the network."""
    reloaded = [when for when in (layer.edited() for layer in (STOPS, *LINES.values())) if when]
    stamps = [layer.newest("LAST_UPDATED") for layer in LINES.values()]
    dates = [arcgis.day(stamp) for stamp in stamps if stamp is not None]
    meta = dict(source(), also_read=[layer.url for layer in LINES.values()], skipped=skipped, warnings=[])
    if len(dates) == len(LINES):
        meta["latest_data"] = min(dates)
        meta["latest_data_meaning"] = "date the council gives its route lines. Stops carry no date of their own."
    if len(reloaded) == 1 + len(LINES):
        meta["layers_reloaded"] = min(reloaded).isoformat(timespec="seconds")
    if len(dates) < len(LINES) or (datetime.now(timezone.utc).date() - date.fromisoformat(min(dates))).days > 60:
        meta["warnings"].append("The route lines are undated or over 60 days old, so routes may have changed since.")
    meta["terms_url"] = "https://www.arcgis.com/home/item.html?id=" + STOPS.item
    return meta


def finish(rows, meta):
    arcgis.usable(rows, meta["skipped"])
    if meta["skipped"]:
        meta["warnings"].insert(0, f"Partial answer. {len(meta['skipped'])} map records could not be read.")
    meta["total"] = len(rows)
    meta["warnings"].append("A route map, not a timetable. It does not show whether a route runs on a given day, or any disruption.")
    return result_envelope(rows, meta)


def metres(value):
    try:
        size = int(value)
    except ValueError:
        size = 0
    if not 10 <= size <= 2000:
        raise argparse.ArgumentTypeError("must be whole metres from 10 to 2000")
    return size


def by_area(args):
    if bool(args.near) == bool(args.bbox):
        raise InputError("Give one area: --near LAT,LON (with --radius-m) or --bbox west,south,east,north.")
    if args.radius_m and not args.near:
        raise InputError("--radius-m goes with --near.")
    size = args.radius_m or 100
    box = arcgis.circle(args.near, size / 1000) if args.near else args.bbox
    if box[0] > REGION[2] or box[2] < REGION[0] or box[1] > REGION[3] or box[3] < REGION[1]:
        raise InputError("That area is outside the Waikato bus network this map covers.")
    if args.near:
        area = {"geometry": f"{args.near[1]:.7f},{args.near[0]:.7f}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                "spatialRel": "esriSpatialRelIntersects", "distance": size, "units": "esriSRUnit_Meter"}
    else:
        area = arcgis.envelope(box)
    skipped = []
    meta = describe(skipped)
    meta["area"] = {"near": list(args.near), "radius_m": size} if args.near else {"bbox": list(args.bbox)}
    features = arcgis.within(STOPS.rows("1=1", **area), box)
    stops, bad = arcgis.read(features, STOPS.key, stop, alone=False)
    skipped += [dict(item, layer="stops") for item in bad]
    routes = {}
    for row in network_lines("1=1", skipped, **area):
        entry = routes.setdefault(row["route_id"], {"route_id": row["route_id"], "route_name": row["route_name"],
                                  "network": row["network"], "passes_here": True, "stops_here": [], "destination_signs": []})
        if row["sign"] not in entry["destination_signs"]:
            entry["destination_signs"].append(row["sign"])
    for row in stops:
        entry = routes.setdefault(row["route_id"], {"route_id": row["route_id"], "route_name": row["route_name"],
                                  "network": None, "passes_here": False, "stops_here": [], "destination_signs": []})
        if row["stop"] not in entry["stops_here"]:
            entry["stops_here"].append(row["stop"])
    rows = sorted(routes.values(), key=lambda row: (not row["stops_here"], row["route_name"]))
    if not rows:
        meta["warnings"].append("No mapped route or stop in this area. Buses outside the council's network are not on this map.")
    if any(not row["stops_here"] for row in rows):
        meta["warnings"].append("Routes with no stops_here pass through but have no mapped stop in this area.")
    if any(not row["passes_here"] for row in rows):
        meta["warnings"].append("Routes with passes_here false have a stop in this area but no line drawn through it. Try a wider area.")
    meta["routes_with_a_stop"] = sum(bool(row["stops_here"]) for row in rows)
    return finish(rows, meta)


def by_stop(args):
    asked = args.stop.strip()
    if re.fullmatch(r"\d{4,12}", asked):
        where = f"STOP_ID='{asked}'"
    else:
        words = fold(asked)
        if len(words) < 3:
            raise InputError("Give a stop number, or at least three letters of the stop's name or street.")
        # Vowels may carry a macron, which this map publishes as other characters. Leave them open, then check locally.
        where = "STOP_NAME LIKE '%" + re.sub(r"[aeiou ]+", "%", words).strip("%") + "%'"
    skipped = []
    meta = describe(skipped)
    found, bad = arcgis.read(STOPS.rows(where), STOPS.key, stop, alone=False)
    skipped += bad
    if not re.fullmatch(r"\d{4,12}", asked):
        found = [row for row in found if words in fold(row["stop"]["stop_name"])]
    stops = {}
    for row in found:
        entry = stops.setdefault(row["stop"]["stop_id"], dict(row["stop"], routes=[]))
        route = {"route_id": row["route_id"], "route_name": row["route_name"]}
        if route not in entry["routes"]:
            entry["routes"].append(route)
    if not stops:
        arcgis.usable(stops, skipped)
        raise InputError(f"No mapped stop matches {asked!r}. Names are street addresses, such as '218B Anglesea St, Hamilton'.")
    rows = sorted(stops.values(), key=lambda row: row["stop_name"])
    for row in rows:
        row["routes"].sort(key=lambda route: route["route_name"])
    shown = runner.page(rows, args, meta)
    answer = finish(shown, meta)
    meta["total"] = len(rows)
    return answer


def all_routes(skipped):
    routes = {}
    for row in network_lines("1=1", skipped):
        entry = routes.setdefault(row["route_id"], {"route_id": row["route_id"], "route_name": row["route_name"],
                                                    "network": row["network"], "destination_signs": []})
        if row["sign"] not in entry["destination_signs"]:
            entry["destination_signs"].append(row["sign"])
    return sorted(routes.values(), key=lambda row: row["route_name"])


def by_route(args):
    skipped = []
    meta = describe(skipped)
    routes = all_routes(skipped)
    if args.command == "routes":
        return finish(routes, meta)
    wanted = fold(args.route)
    hits = [row for row in routes if args.route.strip() == row["route_id"] or fold(row["route_name"]) == wanted]
    hits = hits or [row for row in routes if wanted and wanted in fold(row["route_name"])]
    if len(hits) != 1:
        names = "; ".join(row["route_name"] for row in hits or routes)
        raise InputError(f"{'Several routes match' if hits else 'No route matches'} {args.route!r}. Choose one of: {names}.")
    found, bad = arcgis.read(STOPS.rows(f"ROUTE_ID='{hits[0]['route_id']}'"), STOPS.key, stop, alone=False)
    skipped += bad
    hits[0]["stops"] = sorted((row["stop"] for row in found), key=lambda item: item["stop_name"])
    meta["stop_order"] = "by name. The map does not give the order a bus serves them."
    return finish(hits, meta)


def lookup(argv):
    parser = runner.Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    area = commands.add_parser("area", help="routes that pass through an area, and their stops there")
    area.add_argument("--near", type=arcgis.place, metavar="LAT,LON", help="point on the street, latitude first (write --near=-37.78,175.27)")
    area.add_argument("--radius-m", type=metres, help="metres from --near (default 100, maximum 2000)")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat", help="WGS84 box instead of --near")
    one = commands.add_parser("stop", help="routes at a stop, by stop number or part of its name")
    one.add_argument("stop")
    runner.add_paging(one, 20)
    route = commands.add_parser("route", help="stops and destination signs of one route")
    route.add_argument("route", help="route name or route id")
    commands.add_parser("routes", help="every route on the map")
    for sub in commands.choices.values():
        sub.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = runner.cli_args.parse(parser, argv)
    return {"area": by_area, "stop": by_stop}.get(args.command, by_route)(args)


def main(argv=None):
    return runner.main(argv, lookup, source)


if __name__ == "__main__":
    raise SystemExit(main())
