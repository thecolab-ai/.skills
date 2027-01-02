#!/usr/bin/env python3
"""Look up width, surface, length and cycling grade of Queenstown Lakes council trail sections."""
import re

import arcgis
from arcgis import Parser, fold, number, text
from provenance import add_spatial_arguments

LAYER = "https://services1.arcgis.com/9YyqaQtDdDR8tupG/ArcGIS/rest/services/QLDC_Parks_Assets/FeatureServer/26"
OWNER = "Queenstown Lakes District Council"
LICENCE = "CC BY 4.0. Contains data sourced from Queenstown Lakes District Council, licensed under CC BY 4.0."
OID = "objectid"
FIELDS = [OID, "TRAILNME", "SITENME", "SUBTYPE", "CYCLEGRADE", "SURFACE", "AVWIDTHM", "LENGTHM", "CYCLE", "SUBLOC",
          "WARD", "ROAD", "OPSTAT", "CONFID", "VERIFICATION", "EditDate"]
IN_USE = "ASSTAT='02'"
WIDEST_M = 20  # no path here is wider, so a bigger figure is an entry error (one record says 2000)
NOT_A_NAME = re.compile(r"\btest\b.*\boffice\b|^add\b.*\bcheck$", re.I)
NOTES = ("Average width per section as recorded for maintenance. It is not a minimum clear width.",
         "Asset register, not live closures or conditions. A section can be shut without this changing.")


def segment(row, lists):
    a = row["attributes"]

    def label(field):
        return text(lists.get(field, {}).get(a[field], a[field]))

    name, width, length = text(a["TRAILNME"]), number(a["AVWIDTHM"]), number(a["LENGTHM"])
    flags = []
    if name and NOT_A_NAME.search(name):
        name = None
        flags.append("the trail name field holds a staff placeholder, so it is left out")
    if width is not None and not 0 < width <= WIDEST_M:
        flags.append(f"average width is recorded as {width:g} m, which is not usable")
        width = None
    if length is not None and length <= 0:
        flags.append(f"length is recorded as {length:g} m, which is not usable")
        length = None
    return {"object_id": a[OID], "trail_name": name, "site_name": text(a["SITENME"]), "locality": text(a["SUBLOC"]),
            "ward": text(a["WARD"]), "near_road": text(a["ROAD"]), "track_type": label("SUBTYPE"),
            "cycle_grade": label("CYCLEGRADE"), "surface": label("SURFACE"), "average_width_m": width,
            "length_m": None if length is None else round(length, 2), "on_cycle_route": label("CYCLE"),
            "register_operating_field": label("OPSTAT"), "data_confidence": label("CONFID"),
            "verification": label("VERIFICATION"), "record_edited": arcgis.nz(a["EditDate"]), "flags": flags}


def load(args, spatial=None):
    info = arcgis.describe(LAYER, FIELDS + ["ASSTAT"])
    rows, short = arcgis.read_all(LAYER, FIELDS, OID, IN_USE, spatial=spatial)
    lists = arcgis.coded(info)
    good, skipped = arcgis.parse_rows(rows, lambda r: segment(r, lists), lambda r: f"objectid {r['attributes'].get(OID)}")
    edited = (info.get("editingInfo") or {}).get("dataLastEditDate")
    return good, skipped, short, lists, arcgis.nz(edited)


def reply(records, latest, skipped, short, matched, notes):
    return arcgis.answer(records, source=LAYER, publisher=OWNER, licence=LICENCE, latest=latest, matched=matched,
                         skipped=skipped, short=short, notes=notes,
                         latest_data_means="last edit to the council's track layer, New Zealand time")


def grade_labels(value, lists):
    grades = lists.get("CYCLEGRADE", {})
    if re.fullmatch(r"[1-6]", value.strip()):
        wanted = {v for v in grades.values() if (v or "").startswith(f"Grade {value.strip()} ")}
        if wanted:
            return wanted
    return arcgis.choose(value, [v for v in grades.values()], "grade")


def segments(args):
    arcgis.check_limit(args)
    for option in ("trail", "locality"):
        if getattr(args, option) is not None:
            arcgis.search_words(getattr(args, option), "--" + option)
    found, skipped, short, lists, latest = load(args, arcgis.place(args, 2.0))
    if args.grade:
        wanted = grade_labels(args.grade, lists)
        found = [r for r in found if r["cycle_grade"] in wanted]
    if args.surface:
        wanted = arcgis.choose(args.surface, list(lists.get("SURFACE", {}).values()), "surface")
        found = [r for r in found if r["surface"] in wanted]
    if args.locality:
        found = [r for r in found if arcgis.has_words(args.locality, r["locality"], r["ward"])]
    if args.trail:
        found = [r for r in found if arcgis.has_words(args.trail, r["trail_name"], r["site_name"])]
    found.sort(key=lambda r: (fold(r["trail_name"] or r["site_name"]) or "~", r["object_id"]))
    shown, note = arcgis.cut(found, args)
    hint = None if found else "No section in the council register matches. Other owners' tracks are not in it. Try the trails command for the names used."
    data = reply(shown, latest, skipped, short, len(found), (note, hint, *NOTES))
    if args.format == "geojson":
        lines = arcgis.shapes(LAYER, [r["object_id"] for r in shown], OID) if shown else {}
        return arcgis.as_geojson(data, [lines.get(r["object_id"]) for r in shown])
    return data


def trails(args):
    if args.trail is not None:
        arcgis.search_words(args.trail, "--trail")
    arcgis.check_limit(args)
    found, skipped, short, _, latest = load(args)
    names = {}
    for r in found:
        if r["trail_name"] and (args.trail is None or arcgis.has_words(args.trail, r["trail_name"])):
            entry = names.setdefault(fold(r["trail_name"]), {"trail_name": r["trail_name"], "sections": 0, "localities": set()})
            entry["sections"] += 1
            entry["localities"].add(r["locality"])
    listed = [{**names[k], "localities": sorted(x for x in names[k]["localities"] if x)} for k in sorted(names)]
    shown, note = arcgis.cut(listed, args)
    unnamed = None if args.trail else f"{sum(not r['trail_name'] for r in found)} sections have no trail name. Find those by site name or place."
    return reply(shown, latest, skipped, short, len(listed), (note, unnamed))


def line(r):
    if "sections" in r:
        return f"{r['trail_name']} | {r['sections']} section{'' if r['sections'] == 1 else 's'} | {', '.join(r['localities']) or 'locality not recorded'}"
    width = "width not recorded" if r["average_width_m"] is None else f"{r['average_width_m']:g} m wide on average"
    length = "length not recorded" if r["length_m"] is None else f"{r['length_m']:,.0f} m long"
    first = f"{r['trail_name'] or 'Unnamed track'} ({r['site_name'] or 'no site name'}, {r['locality'] or 'no locality'}) #{r['object_id']}"
    rest = f"  {width} | {length} | surface: {r['surface'] or 'not recorded'} | {r['cycle_grade'] or 'no cycle grade recorded'}"
    return "\n".join([first, rest, *(f"  check: {f}" for f in r["flags"])])


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p = sub.add_parser("segments", help="sections with width, surface, length and grade", allow_abbrev=False)
    p.add_argument("--trail", help="words in the trail or site name")
    p.add_argument("--locality", help="words in the suburb, town or ward")
    p.add_argument("--grade", help="cycling grade 1 to 6, or walking")
    p.add_argument("--surface", help="surface as the council words it, such as metalled or concrete")
    arcgis.spot_arguments(p, 2)
    add_spatial_arguments(p)
    arcgis.limit_argument(p, 50)
    p.add_argument("--json", action="store_true", help="print JSON")
    p.set_defaults(ask=segments)
    p = sub.add_parser("trails", help="trail names in the register", allow_abbrev=False)
    p.add_argument("--trail", help="words in the trail name")
    arcgis.limit_argument(p, 500)
    p.add_argument("--json", action="store_true", help="print JSON")
    p.set_defaults(ask=trails)
    return arcgis.run(parser, argv, source=LAYER, publisher=OWNER, line=line)


if __name__ == "__main__":
    raise SystemExit(main())
