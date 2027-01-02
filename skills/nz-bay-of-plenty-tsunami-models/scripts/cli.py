#!/usr/bin/env python3
"""Check a point against three modelled tsunami extents in the Bay of Plenty."""
from __future__ import annotations

import json
import math

import arcgis
from arcgis import Answer, ArgumentParser

SERVICE = "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/NaturalHazard_TsunamiInundation_MaxDepth_{}_2025/FeatureServer/0"
PUBLISHER = "Bay of Plenty Regional Council"
LICENCE = "CC BY-ND 4.0, Bay of Plenty Regional Council"
STUDY = ("Roger JHM, Gusman AR, Hughes L, Wang X, Lukovic B, Power W, Mueller C, Burbidge D 2024. Comprehensive Tsunami "
         "Inundation Modelling and Evacuation Zone Mapping - GNS Science: Final Report. GNS Science Consultancy Report 2024/139")
SCENARIOS = {
    "2 m wave": (SERVICE.format("2mWave"), "eb8cc28ec47e4ee7a2b67938127a1da3"),
    "5 m wave": (SERVICE.format("5mWave"), "1a3eeabcb74a439ba9b01a2655b7a97b"),
    "2,500-year": (SERVICE.format("2500ARI"), "02206a4b5db742959d174bee857cf1ad"),
}
FIELDS = {"OBJECTID": "OID", "Zone": "String"}
REACH = (175.898, -38.084, 178.144, -37.164)  # the box around everything mapped
# The region's boundary at 1 January 2025, simplified to about 2 km. Stats NZ, CC BY 4.0.
REGION = (
    (176.27, -38.21), (176.23, -38.24), (176.19, -38.2), (176.15, -38.22), (176.08, -38.15), (176.06, -38.03),
    (175.95, -37.96), (175.97, -37.88), (175.91, -37.83), (175.93, -37.78), (175.81, -37.51), (175.83, -37.47),
    (175.9, -37.5), (175.86, -37.46), (175.92, -37.38), (176.35, -36.89), (176.31, -37.07), (176.49, -37.16),
    (176.53, -37.25), (176.51, -37.35), (176.72, -37.48), (176.81, -37.62), (176.95, -37.62), (176.89, -37.54),
    (176.88, -37.45), (176.92, -37.36), (177.11, -37.28), (177.21, -37.28), (177.39, -37.39), (177.44, -37.48),
    (177.44, -37.58), (177.34, -37.69), (177.19, -37.74), (177.25, -37.79), (177.35, -37.77), (177.54, -37.54),
    (177.94, -37.34), (178.06, -37.34), (178.11, -37.6), (177.98, -37.61), (177.98, -37.74), (177.99, -37.76),
    (178.04, -37.73), (178.07, -37.76), (177.97, -37.84), (177.86, -38.11), (177.68, -38.01), (177.7, -38.11),
    (177.6, -38.19), (177.5, -38.21), (177.46, -38.33), (177.24, -38.43), (177.25, -38.51), (177.1, -38.63),
    (177.05, -38.62), (176.97, -38.7), (176.89, -38.67), (176.77, -38.68), (176.71, -38.73), (176.7, -38.86),
    (176.52, -38.8), (176.44, -38.92), (176.45, -39), (176.26, -38.89), (176.25, -38.81), (176.47, -38.54),
    (176.5, -38.4), (176.44, -38.31), (176.39, -38.32),
)
SLACK = 3000  # metres, wider than the simplification
NOT_LIVE = ("Modelling, not a warning, an evacuation zone or a depth. The colour words name the maps and are not evacuation zones. "
            "After a long or strong earthquake near the coast, go to high ground or inland at once.")
MISS = "Outside a modelled area does not mean safe. The source does not mark the edge of the area that was modelled."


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


def check(url: str, item: str, args, reached: bool):
    """What one map says about the point, and when the map last changed."""
    layer = arcgis.open_layer(url, item, FIELDS)
    if not reached:
        return {"inside": None, "zone_label": None}, layer
    hits = arcgis.read(url, FIELDS, **arcgis.near(args.lat, args.lon)).features
    labels = sorted({arcgis.text(hit["attributes"]["Zone"]) or "" for hit in hits} - {""})
    record = {"inside": bool(hits), "zone_label": ", ".join(labels) or None}
    if args.within:
        record["mapped_nearby"] = bool(hits) or arcgis.count(url, "1=1", **arcgis.near(args.lat, args.lon, args.within)) > 0
    return record, layer


def at(args) -> Answer:
    west, south, east, north = REACH
    reached = west <= args.lon <= east and south <= args.lat <= north
    results, sources, warnings, edits, failure = [], [], [], [], None
    for scenario, (url, item) in SCENARIOS.items():
        source = {"title": scenario, "publisher": f"{PUBLISHER} ({scenario})", "source_url": url, "checked": reached}
        try:
            record, layer = check(url, item, args, reached)
        except (arcgis.nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            failure = failure or exc
            record = {"inside": None, "zone_label": None}
            source.update(checked=False, error=str(exc)[:200])
            warnings.append(f"The {scenario} map was NOT checked: {str(exc)[:160]}")
        else:
            edits.append(layer.edited)
            source["latest_data"] = layer.edited.isoformat(timespec="seconds")
        results.append({"scenario": scenario, "checked": source["checked"], **record})
        sources.append(source)
    if not edits:
        raise failure
    if reached and not in_region(args.lat, args.lon) and not any(
            row["inside"] or row.get("mapped_nearby") for row in results):
        reached = False  # in the box around the maps, but not a place this council had modelled
        results = [{"scenario": row["scenario"], "checked": row["checked"], "inside": None, "zone_label": None}
                   for row in results]
    if not reached:
        warnings.append("This point is beyond the maps, which cover only the Bay of Plenty coast. They say nothing about it.")
    if any(row["inside"] is False for row in results):
        warnings.append(MISS)
    return Answer(source_url=SCENARIOS["2 m wave"][0], publisher=PUBLISHER, licence=LICENCE, results=results, edited=min(edits),
                  edited_means="last change to the oldest map file read, not the date of the modelling", partial=failure is not None,
                  warnings=[*warnings, NOT_LIVE],
                  extra={"sources": sources, "study": STUDY, "point": {"lat": args.lat, "lon": args.lon}, "within_m": args.within})


def line(row) -> str:
    said = {True: "INSIDE the modelled extent", False: "not inside the modelled extent", None: "NO ANSWER"}[row["inside"]]
    near = ""
    if row["inside"] is False and "mapped_nearby" in row:
        near = " | mapped area " + ("comes" if row["mapped_nearby"] else "does not come") + " within the distance asked"
    return f"{row['scenario']} | {said}{near}" + (f" | council's label: {row['zone_label']}" if row["zone_label"] else "")


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("at", help="whether a point is inside each modelled extent")
    arcgis.add_point(one)
    one.add_argument("--within", type=arcgis.whole(1, 5000), metavar="METRES", help="also say if the mapped area comes this close")
    arcgis.add_output(one)
    one.set_defaults(run=at)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (SCENARIOS["2 m wave"][0], PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
