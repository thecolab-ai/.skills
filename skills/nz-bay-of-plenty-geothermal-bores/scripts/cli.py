#!/usr/bin/env python3
"""Geothermal bores on the Bay of Plenty Regional Council register."""
from __future__ import annotations

from collections import Counter

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

LAYER = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/WellBoreLocations/FeatureServer/0"
ITEM = "fce8273f90b247c089c80dd94921eb68"
PUBLISHER = "Bay of Plenty Regional Council"
LICENCE = "CC BY-ND 4.0, Bay of Plenty Regional Council"
FIELDS = {"OBJECTID": "OID", "BOPRC_Ref": "String", "BoreType": "String", "BoreStatus": "String",
          "Status": "String", "GeothermalField": "String", "BoreDepth_m": "Double", "CasingDepth_m": "Double",
          "CasingDiameter_mm": "Integer", "BoreTemp_degC": "Double", "DrillingDate": "Date",
          "DrillingMethod": "String", "BoreUse": "String", "HeatExchangeMethod": "String",
          "DataQuality": "String", "Accuracy": "String", "last_edited_date": "Date"}
GEOTHERMAL = "BoreType = 'Geothermal'"
HOTTEST = 350  # where the depth is not recorded
LIMITS = "Temperatures are single recorded values without a date, not current readings."


def too_hot(heat, depth) -> bool:
    """Whether a temperature is over 20 percent above the boiling point of water at the foot of the bore."""
    if depth is None or depth <= 0:
        return heat > HOTTEST
    pressure = 1.013 + 0.0981 * depth  # bar, under a full column of cold water
    return heat > min(HOTTEST, 1.2 * 100 * pressure ** 0.25)


def parse(feature) -> dict:
    row = feature["attributes"]
    if row["BoreType"] != "Geothermal":
        raise ValueError("not a geothermal bore")
    heat = arcgis.number(row["BoreTemp_degC"])
    place = arcgis.lon_lat(feature)
    record = {
        "reference": arcgis.required(row["BOPRC_Ref"]),
        "geothermal_field": arcgis.text(row["GeothermalField"]),
        "bore_status": arcgis.text(row["BoreStatus"]), "record_status": arcgis.text(row["Status"]),
        "depth_m": arcgis.number(row["BoreDepth_m"]), "temperature_c": heat,
        "casing_depth_m": arcgis.number(row["CasingDepth_m"]),
        "casing_diameter_mm": arcgis.number(row["CasingDiameter_mm"]),
        "use": arcgis.text(row["BoreUse"]), "heat_exchange": arcgis.text(row["HeatExchangeMethod"]),
        "drilled": arcgis.nz_date(row["DrillingDate"]), "drilling_method": arcgis.text(row["DrillingMethod"]),
        "data_quality": arcgis.text(row["DataQuality"]), "location_accuracy": arcgis.text(row["Accuracy"]),
        "lat": place[1] if place else None, "lon": place[0] if place else None,
        "register_updated": arcgis.nz_date(row["last_edited_date"]),
    }
    if heat is not None and heat <= 0:
        record["check"] = f"The register gives {heat} °C, which is not a believable bore temperature."
    elif heat is not None and too_hot(heat, record["depth_m"]):
        deep = f" at {record['depth_m']} m deep" if record["depth_m"] else ""
        record["check"] = f"The register gives {heat} °C, which is not a believable bore temperature{deep}."
    return record


def load(where=GEOTHERMAL, **spatial):
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, where=where, order="BOPRC_Ref,OBJECTID", positions=True, **spatial)
    records, skipped = arcgis.parse_each(rows.features, parse, names=("BOPRC_Ref",))
    return layer, rows, records, skipped


def answer(loaded, warnings=(), extra=None, **page) -> Answer:
    layer, rows, _, skipped = loaded
    return Answer(source_url=LAYER, publisher=PUBLISHER, licence=LICENCE, edited=layer.edited,
                  edited_means="last change to the register", skipped=skipped, partial=rows.partial,
                  warnings=[*rows.warnings, *warnings], extra=extra or {}, **page)


def bore(args) -> Answer:
    reference = args.reference.strip().upper()
    if not reference:
        raise InputError("give a bore reference such as RR347")
    loaded = load(f"{GEOTHERMAL} AND UPPER(BOPRC_Ref) = {arcgis.quoted(reference)}")
    found = loaded[2]
    warnings = [LIMITS] if found else [f"No geothermal bore on the register has the reference {reference}. "
                                       "Cold and warm water bores are not covered."]
    if not found and not arcgis.count(LAYER, GEOTHERMAL):
        raise SourceError("the register holds no geothermal bores")
    return answer(loaded, warnings, results=found)


def bores(args) -> Answer:
    if args.within and args.lat is None:
        raise InputError("--within needs --lat and --lon")
    if (args.lat is None) != (args.lon is None):
        raise InputError("--lat and --lon go together")
    if args.lat is not None and args.bbox:
        raise InputError("use a point or a --bbox, not both")
    if args.lat is not None and not args.within:
        raise InputError("a point needs --within METRES")
    loaded = load()
    records = loaded[2]
    if not records:
        raise SourceError("the register holds no geothermal bores")
    fields = {row["geothermal_field"] for row in records if row["geothermal_field"]}
    states = {row["bore_status"] for row in records if row["bore_status"]}
    unnamed = sum(row["geothermal_field"] is None for row in records)
    warnings = [LIMITS]
    if args.field:
        field = None if arcgis.fold(args.field) == "none" else arcgis.pick(args.field, fields, "geothermal field")
        records = [row for row in records if row["geothermal_field"] == field]
        if field and unnamed:
            warnings.append(f"{unnamed} other geothermal bores have no field recorded, and some may be in {field}.")
    if args.state:
        state = arcgis.pick(args.state, states, "bore status")
        records = [row for row in records if row["bore_status"] == state]
    unplaced = 0
    if args.bbox or args.within:
        unplaced = sum(row["lat"] is None for row in records)
        records = [row for row in records if row["lat"] is not None]
        if unplaced:
            warnings.append(f"{unplaced} bores have no position and could not be checked.")
    if args.bbox:
        west, south, east, north = args.bbox
        records = [row for row in records if west <= row["lon"] <= east and south <= row["lat"] <= north]
    if args.within:
        records = [{"distance_m": arcgis.distance_m(args.lat, args.lon, row["lat"], row["lon"]), **row}
                   for row in records]
        records = sorted((row for row in records if row["distance_m"] <= args.within),
                         key=lambda row: row["distance_m"])
    if not records:
        warnings.append("No geothermal bore on the register matches.")
    made = answer(loaded, warnings, **arcgis.cut(records, args))
    made.partial = made.partial or bool(unplaced)
    return made


def counts(args) -> Answer:
    loaded = load()
    if not loaded[2]:
        raise SourceError("the register holds no geothermal bores")
    totals: dict = {}
    for row in loaded[2]:
        totals.setdefault(row["geothermal_field"], Counter())[row["bore_status"] or "not stated"] += 1
    results = [{"geothermal_field": name, "bores": sum(found.values()), "by_bore_status": dict(found.most_common())}
               for name, found in sorted(totals.items(), key=lambda pair: -sum(pair[1].values()))]
    return answer(loaded, results=results)


def line(row) -> str:
    field = row["geothermal_field"] or "field not recorded"
    if "bores" in row:
        return f"{field}: {row['bores']} bores | " + ", ".join(f"{n} {k}" for k, n in row["by_bore_status"].items())

    def show(value, unit):
        return "not recorded" if value is None else f"{value} {unit}"

    away = f"{row['distance_m']} m away | " if "distance_m" in row else ""
    parts = [f"{away}{row['reference']}", field, row["bore_status"] or "status not recorded",
             f"depth {show(row['depth_m'], 'm')}", f"temperature {show(row['temperature_c'], '°C')}",
             f"drilled {row['drilled'] or 'not recorded'}", row["use"] or "use not recorded",
             f"{row['lat']}, {row['lon']}"]
    if row["record_status"] != row["bore_status"]:
        parts.append(f"record status {row['record_status'] or 'not recorded'}")
    if "check" in row:
        parts.append(f"CHECK: {row['check']}")
    return " | ".join(parts)


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("bore", help="one bore by reference")
    one.add_argument("reference", help="council bore reference, for example RR347")
    one.set_defaults(run=bore)
    two = sub.add_parser("bores", help="bores by field, status or place")
    two.add_argument("--field", help="geothermal field, or none for records without one")
    two.add_argument("--state", help="bore status, for example Active or Grouted")
    arcgis.add_bbox(two)
    arcgis.add_point(two, needed=False)
    two.add_argument("--within", type=arcgis.whole(1, 50000), metavar="METRES", help="distance from the point")
    arcgis.add_paging(two, 25, 700)
    two.set_defaults(run=bores)
    three = sub.add_parser("counts", help="number of bores by field and status")
    three.set_defaults(run=counts)
    for command in (one, two, three):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (LAYER, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
