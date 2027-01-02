#!/usr/bin/env python3
"""Hawke's Bay flood extents observed by the region's councils."""
from __future__ import annotations

import math

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

LAYER = "https://services1.arcgis.com/hWByVnSkh6ElzHkf/arcgis/rest/services/Flood_Extent_Observations_gdb/FeatureServer/0"
ITEM = "674a0badb22848c7a1af09159d8bcd26"
PUBLISHER = "Hawke's Bay Regional Council"
LICENCE = ("CC BY 4.0. Hastings District Council, Wairoa District Council, Central Hawke's Bay District "
           "Council, Napier City Council, Hawke's Bay Regional Council")
FIELDS = {"OBJECTID": "OID", "Version": "SmallInteger", "Event": "String",
          "ObservationMethod": "String", "Status": "String"}
CURRENT = "Status = 'Current'"
# The region's boundary at 1 January 2025, simplified to about 2 km. Stats NZ, CC BY 4.0.
REGION = (
    (177.32, -39.43), (177.36, -39.65), (177.29, -39.79), (177.28, -39.89), (177.16, -40.05), (177.12, -40.21),
    (176.92, -40.4), (176.89, -40.49), (176.56, -40.41), (176.46, -40.41), (176.37, -40.36), (176.41, -40.33),
    (176.36, -40.2), (176.38, -40.16), (176.31, -40.12), (176.32, -40.09), (176.24, -40.03), (176.14, -40.03),
    (176.09, -40), (176.2, -39.67), (176.14, -39.58), (176.19, -39.51), (176.14, -39.48), (176.11, -39.38),
    (176.04, -39.37), (176.12, -39.33), (176.08, -39.26), (176.12, -39.22), (176.07, -39.21), (176.09, -39.13),
    (176.17, -39.08), (176.15, -39.04), (176.26, -38.95), (176.25, -38.89), (176.31, -38.9), (176.33, -38.95),
    (176.45, -39), (176.44, -38.92), (176.52, -38.8), (176.7, -38.86), (176.71, -38.73), (176.77, -38.68),
    (176.89, -38.67), (176.97, -38.7), (177.12, -38.58), (177.31, -38.66), (177.31, -38.6), (177.45, -38.64),
    (177.41, -38.7), (177.47, -38.71), (177.53, -38.82), (177.59, -38.8), (177.64, -38.87), (177.66, -38.85),
    (177.66, -38.91), (177.8, -38.89), (177.86, -38.97), (178.23, -39), (178.26, -39.12), (178.19, -39.34),
    (178.01, -39.48), (177.86, -39.51), (177.72, -39.47), (177.63, -39.39), (177.59, -39.26), (177.29, -39.31),
)
SLACK = 3000  # metres, wider than the simplification
LIMITS = ("Extents only: no depth, and a building inside one may not have flooded.",
          "Not a hazard rating. The councils say it cannot replace a site investigation.")
NAMES = {"NIWE Feb 2023": "Cyclone Gabrielle"}


def in_region(lat: float, lon: float) -> bool:
    """Whether a point is inside the regional boundary, or close enough that the simple outline cannot say."""
    east, inside = math.cos(math.radians(lat)) * 111_320, False
    for (x1, y1), (x2, y2) in zip(REGION, REGION[1:] + REGION[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
        ax, ay, bx, by = (x1 - lon) * east, (y1 - lat) * 111_320, (x2 - lon) * east, (y2 - lat) * 111_320
        along = -(ax * (bx - ax) + ay * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
        along = min(1.0, max(0.0, along))
        if math.hypot(ax + along * (bx - ax), ay + along * (by - ay)) <= SLACK:
            return True
    return inside


def parse(feature) -> dict:
    row = feature["attributes"]
    if row["Status"] != "Current":
        raise ValueError("not a current record")
    return {"event": arcgis.required(row["Event"]), "version": arcgis.number(row["Version"]),
            "observation_method": arcgis.text(row["ObservationMethod"])}


def grouped(records, **extra) -> list:
    """One result for each event, version and method, with the number of mapped areas."""
    totals: dict = {}
    for record in records:
        key = tuple(record.values())
        totals.setdefault(key, {**record, "also_called": NAMES.get(record["event"]), **extra, "mapped_areas": 0})
        totals[key]["mapped_areas"] += 1
    return sorted(totals.values(), key=lambda row: (row["event"], str(row["version"]), str(row["observation_method"])))


def answer(layer, results, skipped, partial, warnings, **extra) -> Answer:
    return Answer(source_url=LAYER, publisher=PUBLISHER, licence=LICENCE, results=results,
                  edited=layer.edited, edited_means="last change to the councils' map",
                  skipped=skipped, partial=partial, warnings=[*warnings, *LIMITS], extra=extra)


def at(args) -> Answer:
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, where=CURRENT, **arcgis.near(args.lat, args.lon))
    features = [(feature, "inside") for feature in rows.features]
    warnings, partial = list(rows.warnings), rows.partial
    if args.within:
        seen = {feature["attributes"]["OBJECTID"] for feature in rows.features}
        around = arcgis.read(LAYER, FIELDS, where=CURRENT, **arcgis.near(args.lat, args.lon, args.within))
        features += [(f, "nearby") for f in around.features if f["attributes"]["OBJECTID"] not in seen]
        warnings += around.warnings
        partial = partial or around.partial
    if not features and not in_region(args.lat, args.lon):
        raise InputError("that point is outside Hawke's Bay, which is all these councils mapped")
    # Read together, so that one odd shape nearby cannot hide a good answer at the point.
    places = {feature["attributes"]["OBJECTID"]: relation for feature, relation in features}
    records, skipped = arcgis.parse_each([feature for feature, _ in features],
                                         lambda f: (places[f["attributes"]["OBJECTID"]], parse(f)), names=("Event",))
    results = [row for relation in ("inside", "nearby")
               for row in grouped([record for place, record in records if place == relation], relation=relation)]
    if not features:
        if not arcgis.count(LAYER, CURRENT):
            raise SourceError("the layer holds no current flood records")
        where = f"within {args.within} m of" if args.within else "at"
        warnings.append(f"No flooding is recorded {where} this point. That is not proof it stayed dry.")
    return answer(layer, results, skipped, partial, warnings,
                  location={"lat": args.lat, "lon": args.lon, "within_m": args.within or 0})


def events(args) -> Answer:
    layer = arcgis.open_layer(LAYER, ITEM, FIELDS)
    rows = arcgis.read(LAYER, FIELDS, where=CURRENT)
    if not rows.features:
        raise SourceError("the layer holds no current flood records")
    records, skipped = arcgis.parse_each(rows.features, parse, names=("Event",))
    return answer(layer, grouped(records), skipped, rows.partial, rows.warnings)


def line(row) -> str:
    name = row["event"] + (f" ({row['also_called']})" if row["also_called"] else "")
    place = f"{row['relation']} | " if "relation" in row else ""
    return (f"{place}{name} | map version {row['version']} | {row['mapped_areas']} mapped area(s) | "
            f"observed by {row['observation_method'] or 'an unstated method'}")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("at", help="flooding recorded at one point")
    arcgis.add_point(one)
    one.add_argument("--within", type=arcgis.whole(1, 2000), metavar="METRES",
                     help="also report flooding this close to the point")
    one.set_defaults(run=at)
    two = sub.add_parser("events", help="flood events in the map")
    two.set_defaults(run=events)
    for command in (one, two):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (LAYER, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
