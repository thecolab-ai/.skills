#!/usr/bin/env python3
"""Look up buoys, beacons and water ski or jet ski areas mapped by Bay of Plenty Regional Council."""
import arcgis
from arcgis import BadRecord, Parser, SkillError, fold, text
from provenance import add_spatial_arguments

ROOT = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services"
MARKS = ROOT + "/MaritimeNavigationalAidAccela/FeatureServer/0"
AREAS = ROOT + "/PersonalWaterCraftAreas/FeatureServer/0"
OWNER = "Bay of Plenty Regional Council"
LICENCE = "CC BY-ND 4.0. Credit Bay of Plenty Regional Council and share the features unchanged."
OID = "OBJECTID"
MARK_FIELDS = [OID, "NavigationalAidID", "NavigationalAidType", "NavigationalAidDescription", "Latitude", "Longitude", "Icon"]
AREA_FIELDS = [OID, "Type", "Location"]
MARK_NOTE = "This is the council's map, not a chart or a live check. Marks can be moved, missing or unlit, so do not navigate by it."
AREA_NOTE = ("These areas were mapped from the council's 2010 navigation bylaw and updated in 2016. "
             "They are map labels, not a ruling on where a ski boat or jet ski may go today.")
NEAR_KM = 1
JET_SKI = {"jet ski", "jetski", "jet skis", "jetskis", "pwc"}


def as_published(value):
    """The source's own words, unchanged. Blank is missing."""
    return value if text(value) else None


def name_of(row):
    return f"OBJECTID {row['attributes'].get(OID)}"


def mark(row):
    a = row["attributes"]
    where = arcgis.point(row)
    if not where:
        raise BadRecord("no mapped position")
    if not text(a["NavigationalAidType"]) and not text(a["Icon"]):
        raise BadRecord("no type")
    return {"object_id": a[OID], "mark_id": as_published(a["NavigationalAidID"]), "structure": as_published(a["NavigationalAidType"]),
            "mark_type": as_published(a["Icon"]), "description": as_published(a["NavigationalAidDescription"]),
            "latitude": round(where[1], 6), "longitude": round(where[0], 6),
            "latitude_published": as_published(a["Latitude"]), "longitude_published": as_published(a["Longitude"])}


def area(row):
    a = row["attributes"]
    if not text(a["Type"]) or not text(a["Location"]):
        raise BadRecord("no type or location")
    return {"object_id": a[OID], "area_type": a["Type"], "location": a["Location"]}


def layer(url, fields, parse, geometry=False):
    info = arcgis.describe(url, fields)
    rows, short = arcgis.read_all(url, fields, OID, geometry=geometry)
    known, skipped = arcgis.parse_rows(rows, parse, name_of)
    if not known:
        raise SkillError(6, "the council's layer is empty")
    edited = arcgis.nz((info.get("editingInfo") or {}).get("dataLastEditDate"))
    return known, skipped, short, edited


def marks(args):
    arcgis.check_limit(args)
    arcgis.place(args, NEAR_KM)
    centre, radius = arcgis.spot(args, NEAR_KM)
    for value, option in ((args.type, "--type"), (args.text, "--text")):
        if value is not None:
            arcgis.search_words(value, option)
    found, skipped, short, edited = layer(MARKS, MARK_FIELDS, mark, geometry=True)
    if args.type is not None:
        kinds = sorted({k["mark_type"] or k["structure"] for k in found})
        found = [k for k in found if arcgis.has_words(args.type, k["mark_type"], k["structure"])]
        if not found:
            raise SkillError(2, f"unknown type {args.type!r}. The council uses: {', '.join(kinds)}")
    if args.text is not None:
        found = [k for k in found if arcgis.has_words(args.text, k["mark_id"], k["description"])]
    if args.bbox:
        west, south, east, north = args.bbox
        found = [k for k in found if west <= k["longitude"] <= east and south <= k["latitude"] <= north]
    if centre:
        for k in found:
            k["distance_km"] = round(arcgis.km(centre, (k["longitude"], k["latitude"])), 3)
        found = sorted((k for k in found if k["distance_km"] <= radius), key=lambda k: k["distance_km"])
    hint = "Descriptions name bays and channels, and seldom the lake. Try the bay, or coordinates."
    shown, note = arcgis.cut(found, args)
    searched = f"Searched within {radius:g} km of the point given. Distances are straight lines." if centre else None
    data = arcgis.answer(shown, source=MARKS, publisher=OWNER, licence=LICENCE, latest=edited, matched=len(found),
                         skipped=skipped, short=short,
                         notes=(note, hint if args.text is not None and not found else None, searched, MARK_NOTE),
                         latest_data_means="last edit to the council's marks layer, New Zealand time")
    if args.format == "geojson":
        return arcgis.as_geojson(data, [{"type": "Point", "coordinates": [k["longitude"], k["latitude"]]} for k in shown])
    return data


def without_lake(value):
    """'Tarawera' and 'Lake Tarawera' are both used for one lake."""
    return " ".join(w for w in fold(value).split() if w != "lake")


def areas(args):
    arcgis.check_limit(args)
    spatial = arcgis.place(args, NEAR_KM)
    if spatial and not args.bbox and args.radius_km is None:
        spatial = arcgis.at((args.lon, args.lat))
    if args.location is not None and not without_lake(args.location):
        raise SkillError(2, "--location needs the name of a lake, bay or place")
    known, skipped, short, edited = layer(AREAS, AREA_FIELDS, area)
    found = known
    if args.type is not None:
        wanted = "Personal Water Craft Area" if fold(args.type) in JET_SKI else args.type
        kinds = arcgis.choose(wanted, [k["area_type"] for k in known], "type")
        found = [k for k in found if k["area_type"] in kinds]
    if args.location is not None:
        wanted = without_lake(args.location)
        named = {k["object_id"] for k in known if arcgis.has_words(wanted, k["location"])}
        if not named:
            raise SkillError(2, f"no mapped area is named {args.location!r}. The council maps: "
                             + "; ".join(sorted({k["location"].strip() for k in known})))
        found = [k for k in found if k["object_id"] in named]
    empty = None
    if spatial:
        hits, cut_short = arcgis.read_all(AREAS, AREA_FIELDS, OID, spatial=spatial)
        here = {h["attributes"][OID] for h in hits}
        found, short = [k for k in found if k["object_id"] in here], short or cut_short
        if not found:
            empty = "No mapped ski or jet ski area here. That does not mean there are no rules here."
    found = sorted(found, key=lambda k: (without_lake(k["location"].split(",")[-1]), fold(k["location"]), k["object_id"]))
    shown, note = arcgis.cut(found, args)
    data = arcgis.answer(shown, source=AREAS, publisher=OWNER, licence=LICENCE, latest=edited, matched=len(found),
                         skipped=skipped, short=short, notes=(note, empty, AREA_NOTE),
                         latest_data_means="last edit to the council's areas layer, New Zealand time")
    if args.format == "geojson":
        outline = arcgis.shapes(AREAS, [k["object_id"] for k in shown], OID) if shown else {}
        return arcgis.as_geojson(data, [outline.get(k["object_id"]) for k in shown])
    return data


def line(r):
    if "area_type" in r:
        return f"{r['area_type']} | {r['location']} | object {r['object_id']}"
    away = f"{r['distance_km']} km | " if "distance_km" in r else ""
    described = f" | {text(r['description'])}" if r["description"] else ""
    return (f"{away}{r['mark_type'] or r['structure']} ({r['structure'] or 'structure not recorded'}) | "
            f"{r['mark_id'] or 'no ID'}{described} | {r['latitude']}, {r['longitude']}")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p = sub.add_parser("marks", help="buoys, beacons and poles", allow_abbrev=False)
    p.add_argument("--type", help='words in the type, such as "5 knot", "ski lane" or beacon')
    p.add_argument("--text", help='words in the ID or description, such as "Hinehopu"')
    arcgis.spot_arguments(p, NEAR_KM)
    p.set_defaults(ask=marks)
    arcgis.limit_argument(p, 50)
    add_spatial_arguments(p)
    p.add_argument("--json", action="store_true", help="print JSON")
    p = sub.add_parser("areas", help="water ski lanes, water ski areas and personal water craft areas", allow_abbrev=False)
    p.add_argument("--type", help='"access lane", "ski area" or "personal water craft"')
    p.add_argument("--location", help='lake, bay or place, such as "Lake Rotoiti"')
    p.add_argument("--lat", type=float, help="WGS84 latitude, negative in New Zealand")
    p.add_argument("--lon", type=float, help="WGS84 longitude")
    p.add_argument("--radius-km", type=float, help="also list areas this near. Without it, only areas that cover the point")
    p.set_defaults(ask=areas)
    arcgis.limit_argument(p, 50)
    add_spatial_arguments(p)
    p.add_argument("--json", action="store_true", help="print JSON")
    return arcgis.run(parser, argv, source=MARKS, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
