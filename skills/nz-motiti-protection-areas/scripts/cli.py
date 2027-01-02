#!/usr/bin/env python3
"""Look up the Motiti Protection Area boundaries and their published GPS reference points."""
import arcgis
from arcgis import BadRecord, Parser, SkillError, text
from provenance import add_spatial_arguments

SERVICE = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/Regional_Coastal_Environment_Plan_Operative/FeatureServer"
AREAS, POINTS = SERVICE + "/128", SERVICE + "/129"
OWNER = "Bay of Plenty Regional Council"
LICENCE = "CC BY-ND 4.0. Credit Bay of Plenty Regional Council and share the features unchanged."
OID = "OBJECTID"
AREA_FIELDS = [OID, "ProtectionAreaName", "ProtectionAreaID"]
POINT_FIELDS = [OID, "ProtectionAreaID", "ProtectionAreaPointID", "ProtectionAreaUniqueID", "Lat_DD", "Long_DD",
                "Lat_DDM", "Long_DDM", "Lat_DMS", "Long_DMS", "X_NZTM", "Y_NZTM"]
# Other names on the council's Motiti Protection Area page, so that they find the right area.
ALSO_CALLED = {"MPA1": "Te Papa Te Porotiti", "MPA2": "Motuhaku Island", "MPA3": "Motunau Island"}
RULES_PAGE = "https://www.boprc.govt.nz/environment/coast-and-ocean/motiti-protection-area/"
PAGE_NOTE = (f"Rules: read {RULES_PAGE}. This lookup gives mapped areas only, "
             "not permission to fish or a position fix for navigation.")


def reference_point(row):
    a = row["attributes"]
    area, name = text(a["ProtectionAreaID"]), text(a["ProtectionAreaPointID"])
    if not area or not name or not text(a["Lat_DDM"]) or not text(a["Long_DDM"]):
        raise BadRecord("no area, point number or coordinates")
    return {"area_id": area, "point": name, "point_id": text(a["ProtectionAreaUniqueID"]),
            "latitude_dd": a["Lat_DD"], "longitude_dd": a["Long_DD"],
            "latitude_ddm": a["Lat_DDM"], "longitude_ddm": a["Long_DDM"],
            "latitude_dms": a["Lat_DMS"], "longitude_dms": a["Long_DMS"], "x_nztm": a["X_NZTM"], "y_nztm": a["Y_NZTM"]}


def protection_area(row):
    a = row["attributes"]
    if not text(a["ProtectionAreaID"]) or not text(a["ProtectionAreaName"]):
        raise BadRecord("no area name or ID")
    return {"object_id": a[OID], "area_id": text(a["ProtectionAreaID"]), "name": text(a["ProtectionAreaName"])}


def areas(args):
    if args.lat is not None and args.lon is not None and not args.bbox:
        arcgis.spot(args, 1)
        spatial = arcgis.at((args.lon, args.lat))
    else:
        spatial = arcgis.place(args, 1)
    info = arcgis.describe(AREAS, AREA_FIELDS)
    arcgis.describe(POINTS, POINT_FIELDS)
    name = lambda r: f"OBJECTID {r['attributes'].get(OID)}"  # noqa: E731
    rows, short = arcgis.read_all(AREAS, AREA_FIELDS, OID)
    known, skipped = arcgis.parse_rows(rows, protection_area, name)
    if not known:
        raise SkillError(6, "the council's layer holds no protection areas")
    found = known
    if args.area is not None:
        ids = [k["area_id"] for k in known if arcgis.fold(args.area) == arcgis.fold(k["area_id"])
               or arcgis.has_words(args.area, k["name"], ALSO_CALLED.get(k["area_id"]), "Motiti Protection Area")]
        if not ids:
            raise SkillError(2, f"unknown area {args.area!r}. The council maps: "
                             + "; ".join(f"{k['area_id']} {k['name']}" for k in sorted(known, key=lambda k: k["area_id"])))
        found = [k for k in found if k["area_id"] in ids]
    if spatial:
        hits, _ = arcgis.read_all(AREAS, AREA_FIELDS, OID, spatial=spatial)
        here = {h["attributes"][OID] for h in hits}
        found = [k for k in found if k["object_id"] in here]
    notes = []
    if found:
        dots, dots_short = arcgis.read_all(POINTS, POINT_FIELDS, OID)
        points, bad = arcgis.parse_rows(dots, reference_point, name)
        skipped, short = skipped + bad, short or dots_short
        for k in found:
            mine = [p for p in points if p["area_id"] == k["area_id"]]
            k["reference_points"] = sorted(mine, key=lambda p: (len(p["point"]), p["point"]))
            if not mine:
                short = short or f"No reference points are published for {k['area_id']}."
    else:
        notes.append("No protection area in this selection covers this place. Other closures and fishing rules can still apply there.")
    found.sort(key=lambda k: k["area_id"])
    latest = arcgis.nz((info.get("editingInfo") or {}).get("dataLastEditDate"))
    data = arcgis.answer(found, source=AREAS, publisher=OWNER, licence=LICENCE, latest=latest, skipped=skipped, short=short,
                         notes=(*notes, PAGE_NOTE), latest_data_means="last edit to the council's map layer, New Zealand time",
                         plan_layer=text(info.get("name")), reference_points_url=POINTS, rules_page=RULES_PAGE)
    if args.format == "geojson":
        outline = arcgis.shapes(AREAS, [k["object_id"] for k in found], OID) if found else {}
        return arcgis.as_geojson(data, [outline.get(k["object_id"]) for k in found])
    return data


def line(k):
    rows = [f"{k['area_id']} {k['name']}"]
    rows += [f"  {p['point']}: {p['latitude_ddm']}, {p['longitude_ddm']}  ({p['latitude_dd']}, {p['longitude_dd']})"
             for p in k["reference_points"]]
    return "\n".join(rows)


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="name or ID, such as Astrolabe, Schooner or MPA3")
    parser.add_argument("--lat", type=float, help="WGS84 latitude of a place to test, negative in New Zealand")
    parser.add_argument("--lon", type=float, help="WGS84 longitude of a place to test")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.set_defaults(ask=areas, radius_km=None)
    return arcgis.run(parser, argv, source=AREAS, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
