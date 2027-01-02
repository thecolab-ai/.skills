#!/usr/bin/env python3
"""Find Marlborough District Council's bus stops and bus routes."""
import arcgis
from arcgis import BadRecord, Parser, SkillError, fold, text
from provenance import add_spatial_arguments

ROOT = "https://services1.arcgis.com/7lDgNNvi1loJ2Vtt/arcgis/rest/services"
STOPS = ROOT + "/Bus_Stops/FeatureServer/5"
LINES = ROOT + "/Bus_Routes/FeatureServer/4"
TIMETABLES = "https://www.marlborough.govt.nz/services/bus-services/bus-routes-in-marlborough"
OWNER = "Marlborough District Council"
LICENCE = "CC BY 4.0. Credit Marlborough District Council."
OID = "OBJECTID"
STOP_FIELDS = [OID, "Id", "Location", "RouteName", "BusStopLocation"]
LINE_FIELDS = [OID, "RouteName"]
UNSET = "default class value"
# The council's timetable page numbers its three routes.
NUMBERS = {"1": "north", "2": "south", "3": "picton"}
TIMES_NOTE = f"No departure times here. Timetables: {TIMETABLES}"
MEANS = "last refresh of the council's stop map, New Zealand time, not a timetable date"
NEAR_KM = 1


def route_key(name):
    """'Picton-Blenheim', 'Blenheim North' and '3' all come down to one word."""
    words = [w for w in fold(name).split() if w not in ("blenheim", "route", "to", "bus", "the")]
    return NUMBERS.get(" ".join(words), " ".join(words))


def stop(row):
    a = row["attributes"]
    where = arcgis.point(row)
    name, routes = text(a["BusStopLocation"]), [r.strip() for r in (text(a["RouteName"]) or "").split("/") if r.strip()]
    if not name or not where:
        raise BadRecord("no stop name or mapped position")
    town = text(a["Location"])
    return {"object_id": a[OID], "stop": name, "town": None if fold(town) in ("", UNSET) else town, "routes": routes,
            "stop_number": a["Id"], "latitude": round(where[1], 6), "longitude": round(where[0], 6)}


def label(row):
    return text(row["attributes"].get("BusStopLocation")) or f"OBJECTID {row['attributes'].get(OID)}"


def load(layer, fields, parse, geometry):
    info = arcgis.describe(layer, fields)
    rows, short = arcgis.read_all(layer, fields, OID, geometry=geometry)
    known, skipped = arcgis.parse_rows(rows, parse, label)
    if not known:
        raise SkillError(6, "the council's layer is empty")
    return known, skipped, short, arcgis.nz((info.get("editingInfo") or {}).get("dataLastEditDate"))


def route_wanted(value, names):
    """The short key of a published route, or an error that lists them."""
    keys = {route_key(n) for n in names}
    if route_key(value) not in keys:
        raise SkillError(2, f"unknown route {value!r}. The council maps: {', '.join(sorted(set(names)))}")
    return route_key(value)


def stops(args):
    arcgis.check_limit(args)
    arcgis.place(args, NEAR_KM)
    centre, radius = arcgis.spot(args, NEAR_KM)
    if args.name is not None:
        arcgis.search_words(args.name, "--name")
    known, skipped, short, edited = load(STOPS, STOP_FIELDS, stop, True)
    found, notes = known, []
    if args.route is not None:
        key = route_wanted(args.route, [r for k in known for r in k["routes"]])
        found = [k for k in found if key in map(route_key, k["routes"])]
        unrouted = [k["stop"] for k in known if not k["routes"]]
        if unrouted:
            notes.append(f"No route is recorded for: {', '.join(unrouted)}.")
    if args.town is not None:
        towns = arcgis.choose(args.town, [k["town"] for k in known], "town")
        unplaced = [k["stop"] for k in known if not k["town"]]
        if unplaced:
            notes.append(f"No town is recorded for: {', '.join(unplaced)}. They are left out of a town list.")
        found = [k for k in found if k["town"] in towns]
    if args.name is not None:
        found = [k for k in found if arcgis.has_words(args.name, k["stop"])]
    if args.bbox:
        west, south, east, north = args.bbox
        found = [k for k in found if west <= k["longitude"] <= east and south <= k["latitude"] <= north]
    if centre:
        for k in known:
            k["distance_km"] = arcgis.km(centre, (k["longitude"], k["latitude"]))
        ranked = sorted(found, key=lambda k: k["distance_km"])
        found = [k for k in ranked if k["distance_km"] <= radius]
        for k in ranked:
            k["distance_km"] = round(k["distance_km"], 3)
        notes.append(f"Searched within {radius:g} km of the point given. Distances are straight lines, not walking distances.")
        if ranked and not found:
            notes.append(f"The nearest is {ranked[0]['stop']}, {ranked[0]['distance_km']} km away.")
    elif args.route is not None:
        found = sorted(found, key=lambda k: (k["stop_number"] is None, k["stop_number"] or 0, k["object_id"]))
    shown, note = arcgis.cut(found, args)
    data = arcgis.answer(shown, source=STOPS, publisher=OWNER, licence=LICENCE, latest=edited, latest_data_means=MEANS,
                         matched=len(found), skipped=skipped, short=short, notes=(note, *notes, TIMES_NOTE), timetables=TIMETABLES)
    if args.format == "geojson":
        return arcgis.as_geojson(data, [{"type": "Point", "coordinates": [k["longitude"], k["latitude"]]} for k in shown])
    return data


def segment(row):
    name = text(row["attributes"]["RouteName"])
    if not name:
        raise BadRecord("no route name")
    return {"object_id": row["attributes"][OID], "route": name}


def routes(args):
    segments, skipped, short, edited = load(LINES, LINE_FIELDS, segment, False)
    if args.route is not None:
        key = route_wanted(args.route, [s["route"] for s in segments])
        segments = [s for s in segments if route_key(s["route"]) == key]
    segments.sort(key=lambda s: (fold(s["route"]), s["object_id"]))
    notes = ["The lines show the streets used, not the direction, the stop order or a diversion.", TIMES_NOTE]
    data = arcgis.answer(segments, source=LINES, publisher=OWNER, licence=LICENCE, latest=edited, latest_data_means=MEANS,
                         skipped=skipped, short=short, notes=notes, timetables=TIMETABLES)
    if args.format == "geojson":
        lines = arcgis.shapes(LINES, [s["object_id"] for s in segments], OID)
        return arcgis.as_geojson(data, [lines.get(s["object_id"]) for s in segments])
    return data


def line(r):
    if "route" in r:
        return f"{r['route']} | mapped line {r['object_id']}"
    away = f"{r['distance_km']} km | " if "distance_km" in r else ""
    number = "no stop number" if r["stop_number"] is None else f"stop {r['stop_number']}"
    return (f"{away}{r['stop']} | {r['town'] or 'town not recorded'} | {', '.join(r['routes']) or 'route not recorded'} | {number} | "
            f"{r['latitude']}, {r['longitude']}")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p = sub.add_parser("stops", help="bus stops, nearest first when a place is given", allow_abbrev=False)
    p.add_argument("--route", help="north, south or picton")
    p.add_argument("--town", help='such as Picton or "Spring Creek"')
    p.add_argument("--name", help="words in the stop's name or address")
    arcgis.spot_arguments(p, NEAR_KM)
    arcgis.limit_argument(p, 100)
    add_spatial_arguments(p)
    p.add_argument("--json", action="store_true", help="print JSON")
    p.set_defaults(ask=stops)
    p = sub.add_parser("routes", help="mapped route lines, best with --format geojson", allow_abbrev=False)
    p.add_argument("--route", help="north, south or picton")
    p.add_argument("--format", choices=("json", "geojson"), default="json", help="geojson adds the line itself")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.set_defaults(ask=routes)
    return arcgis.run(parser, argv, source=STOPS, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
