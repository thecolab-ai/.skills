#!/usr/bin/env python3
"""Mobility parks, loading zones, time limits and car parks on Waimakariri District Council's parking map."""
# Every answer has source_url, publisher, licence, retrieved_at and latest_data.
from __future__ import annotations

import re
import sys

import arcgis
import source
from provenance import add_spatial_arguments, geojson_envelope
from source import InputError, SourceError, finish

SERVICE = ("https://gisservices.waimakariri.govt.nz/arcgis/rest/services/Parking/"
           "Waimakariri_District_Council_Parking/MapServer")
HOSTS = ("gisservices.waimakariri.govt.nz",)
PUBLISHER = "Waimakariri District Council"
LICENCE = "CC BY 4.0"
# Layer 4 repeats the mobility parks of layer 5, so it is not read. `applicabe_hours` is the council's spelling.
LAYERS = {
    5: ("point", {"town": "location", "street": "location_street", "place_note": "more_info", "restriction": "restriction_condition",
                  "comment": "restriction_text", "hours": "applicable_hours", "time_limit": "time_limit", "monitored_by_council": "wdc_enforced"}),
    6: ("street section", {"town": "location", "street": "location_street", "place_note": "more_info", "restriction": "restriction_type",
                           "comment": "restriction_comment", "hours": "applicabe_hours", "time_limit": "time_limit",
                           "spaces": "number_spaces", "fee": "parking_fee", "monitored_by_council": "wdc_monitored"}),
    7: ("car park", {"name": "name", "town": "location", "street": "street", "place_note": "more_info", "restriction": "restriction_type",
                     "comment": "restriction_comment", "hours": "applicable_hours", "time_limit": "time_limit",
                     "spaces": "number_spaces", "fee": "parking_fees", "monitored_by_council": "wdc_monitored"}),
}
KINDS = {"mobility": "Mobility Parking", "loading": "Loading Zone", "ev": "EV Only", "authorised": "Authorised Vehicles",
         "no-stopping": "No Stopping"}
OTHER = ("motorcycle", "time-limit", "car-park", "all")
SHORT = {"st": "street", "rd": "road", "ave": "avenue", "blvd": "boulevard", "dr": "drive", "pl": "place", "tce": "terrace"}
MONTHS = "January February March April May June July August September October November December".split()


def words(value):
    return [SHORT.get(w, w) for w in re.findall(r"[a-z0-9]+", str(value).casefold().replace("'", ""))]


def cell(value):
    if isinstance(value, str):
        value = " ".join(value.split())
        return None if value in ("", "None") else value  # two rows hold the word None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def pair(point):
    lon, lat = point[:2]
    if not (165 < lon < 180 and -48 < lat < -33):
        raise ValueError("outside New Zealand")
    return [round(lon, 6), round(lat, 6)]


def shape(kind, raw):
    """GeoJSON geometry and its box, or (None, None) when the place on the map cannot be read."""
    try:
        if kind == "point":
            points = [pair((raw["x"], raw["y"]))]
            geometry = {"type": "Point", "coordinates": points[0]}
        elif kind == "street section":
            paths = [[pair(p) for p in path] for path in raw["paths"]]
            if any(len(path) < 2 for path in paths):
                return None, None
            points = [p for path in paths for p in path]
            geometry = {"type": "LineString", "coordinates": paths[0]} if len(paths) == 1 else {"type": "MultiLineString", "coordinates": paths}
        else:
            polygons = []
            for ring in ([pair(p) for p in ring] for ring in raw["rings"]):
                if len(ring) < 4 or ring[0] != ring[-1]:
                    return None, None
                area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))
                # ArcGIS draws outer rings clockwise and holes the other way. GeoJSON wants the reverse.
                if area <= 0 or not polygons:
                    polygons.append([ring[::-1] if area <= 0 else ring])
                else:
                    polygons[-1].append(ring[::-1])
            points = [p for polygon in polygons for ring in polygon for p in ring]
            geometry = {"type": "Polygon", "coordinates": polygons[0]} if len(polygons) == 1 else {"type": "MultiPolygon", "coordinates": polygons}
        return geometry, [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]
    except (TypeError, KeyError, ValueError, IndexError):
        return None, None


def schedule_date(meta):
    """The council states the age of its schedule only in the layer descriptions."""
    data = source.fetch_json(f"{SERVICE}/layers?f=json", HOSTS)
    arcgis.empty_page.no_error(data)
    layers = data.get("layers")
    texts = [str(layer.get("description")) for layer in layers if isinstance(layer, dict)] if isinstance(layers, list) else []
    dates = {(int(m[2]), MONTHS.index(m[1]) + 1) for t in texts for m in re.finditer(rf"updated ({'|'.join(MONTHS)}) (\d{{4}})", t)}
    if not dates:
        return ["The map no longer says when its parking schedule was updated."]
    year, month = min(dates)
    meta["latest_data"] = f"{year}-{month:02}"
    return [f"The map shows the council's parking schedule as updated in {MONTHS[month - 1]} {year}. Signs on the street decide."]


def load():
    records, skipped = [], []
    for layer, (kind, columns) in LAYERS.items():
        rows = arcgis.rows(SERVICE, layer, ("OBJECTID", *columns.values()), HOSTS, geometry=True)
        if not rows:
            skipped.append((None, f"layer {layer} returned no {kind} records"))
        for cells, raw in rows:
            values = {name: cell(cells[column]) for name, column in columns.items()}
            if values["restriction"]:
                values["restriction"] = str(values["restriction"]).replace("_", " ")
            minutes = re.fullmatch(r"P(\d{1,3})", str(values["time_limit"]))
            values["time_limit_minutes"] = int(minutes[1]) if minutes else None
            geometry, box = shape(kind, raw)
            record = {"mapped_as": kind, **values, "source_row": f"layer {layer} row {cells['OBJECTID']}"}
            if kind == "point":
                record["longitude"], record["latitude"] = geometry["coordinates"] if geometry else (None, None)
            else:
                record["bbox"] = box
            record["_geometry"], record["_box"] = geometry, box
            records.append(record)
            if geometry is None:
                skipped.append((record, f"{record['source_row']} ({values['street'] or 'no street'}): its place on the map cannot be read"))
    if not records:
        raise SourceError("the parking layers are empty")
    return records, skipped


def wanted(record, kind):
    if kind == "all":
        return True
    if kind == "car-park":
        return record["mapped_as"] == "car park"
    if kind == "time-limit":
        return record["time_limit"] is not None
    if kind == "motorcycle":
        return "motorcycle" in str(record["comment"]).casefold()
    return str(record["restriction"]).casefold() == KINDS[kind].casefold()


def match(records, key, text):
    """Records whose town or street has all the words asked for."""
    asked = set(words(text))
    found = [r for r in records if asked and r[key] and asked <= set(words(r[key]))]
    if not found:
        raise InputError(f"no {key} matches {text!r}. The map lists: " + "; ".join(sorted({r[key] for r in records if r[key]})))
    return found


def do_find(args, meta):
    records, unread = load()
    notes = schedule_date(meta)
    chosen = records
    if args.town:
        chosen = match(chosen, "town", args.town)
        unnamed = [r["source_row"] for r in records if r["town"] is None and wanted(r, args.kind)]
        if unnamed:
            notes.append(f"{len(unnamed)} more on the map have no town, so they are left out here: {', '.join(unnamed)}. Use --bbox or no --town to see them.")
    if args.street:
        chosen = match(chosen, "street", args.street)
    chosen = [r for r in chosen if wanted(r, args.kind)]
    skipped = [text for record, text in unread if record is None or any(record is r for r in chosen)]
    if args.bbox:
        west, south, east, north = args.bbox
        chosen = [r for r in chosen if r["_box"] and r["_box"][0] <= east and r["_box"][2] >= west and r["_box"][1] <= north and r["_box"][3] >= south]
    if any(r["time_limit"] and r["time_limit_minutes"] is None for r in chosen):
        notes.append("A time limit without P in front is printed as the map has it. Its unit is not stated.")
    if chosen:
        notes.append("null means the map does not say. It does not mean free, unlimited or unrestricted.")
    meta["total"] = len(records)
    return finish(meta, chosen, skipped, notes)


def do_places(args, meta):
    records, unread = load()
    notes = schedule_date(meta)
    towns = {}
    for r in records:
        entry = towns.setdefault(r["town"], {"town": r["town"], "records": 0, "streets": set()})
        entry["records"] += 1
        entry["streets"].add(r["street"])
    results = [{**t, "streets": sorted(s for s in t["streets"] if s)} for _, t in sorted(towns.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))]
    return finish(meta, results, [text for record, text in unread if record is None], notes)


def build_parser():
    parser = source.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=source.Parser)
    find = sub.add_parser("find", help="mapped parking restrictions and car parks")
    find.add_argument("kind", choices=(*KINDS, *OTHER), help="what to look for")
    find.add_argument("--town", help="Rangiora, Kaiapoi, Woodend, Pegasus, Oxford and others; see places")
    find.add_argument("--street", help="street name, or words from it")
    add_spatial_arguments(find)
    places = sub.add_parser("places", help="towns and streets on the map")
    for command in (find, places):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


HANDLERS = {"find": do_find, "places": do_places}


def lookup(argv):
    data = source.lookup(build_parser(), HANDLERS, argv, SERVICE, PUBLISHER, LICENCE)
    if "error" in data:
        return data
    pairs = [(r.pop("_geometry", None), r.pop("_box", None), r) for r in data["results"]]
    if wants_geojson(argv):
        return geojson_envelope([{"type": "Feature", "geometry": geometry, "properties": r} for geometry, _, r in pairs], data["meta"])
    return data


def wants_geojson(argv):
    return "--format=geojson" in argv or any(a == "--format" and b == "geojson" for a, b in zip(argv, argv[1:]))


def line(r):
    if "streets" in r:
        return f"{r['town'] or 'No town given'}: {r['records']} records on {', '.join(r['streets']) or 'no named street'}"
    name = f"{r['name']}, " if r.get("name") else ""
    where = ", ".join(x for x in (r["street"], r["town"], f"near {r['place_note']}" if r["place_note"] else None) if x) or "no street given"
    facts = [r["restriction"], r["comment"], f"limit {r['time_limit']}" if r["time_limit"] else "no time limit given", r["hours"],
             f"{r['spaces']} spaces" if r.get("spaces") is not None else None]
    spot = f" [{r['latitude']}, {r['longitude']}]" if r.get("latitude") is not None else ""
    return f"{name}{where} ({r['mapped_as']}): " + ", ".join(str(f) for f in facts if f) + spot


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return source.show(lookup(argv), [*argv, "--json"] if wants_geojson(argv) else argv, line)


if __name__ == "__main__":
    raise SystemExit(main())
