#!/usr/bin/env python3
"""Which Waikato lake catchments cover a place, and whether the Waipā District Plan maps its soil as peat."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.gather().
from __future__ import annotations

import arcgis
from arcgis import Layer, Parser, Record

SOURCE_URL = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_HEALTHY_RIV_FMU_LAKE/FeatureServer/0"
WAIPA = "https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services"
PUBLISHER = "Waikato Regional Council"
LICENCE = "CC BY 4.0. Credit Waikato Regional Council."
WAIPA_LICENCE = "CC BY 4.0. Credit Waipā District Council."
LAKES = Layer("regional-lake-catchment", "Waikato lake management unit catchments", SOURCE_URL, PUBLISHER, LICENCE, "polygon",
              ("FMU_LAKE_NAME", "FMU_LAKE_TYPE", "ORDER_RANK"), ("AREA_HA",))
CATCHMENTS = Layer("waipa-peat-lake-catchment", "Waipā District Plan peat lake catchment areas",
                   WAIPA + "/WaipaDistrictPlan_PeatLakeCatchmentAreas/FeatureServer/0", "Waipā District Council", WAIPA_LICENCE,
                   "polygon", ("Name",), ("AreaHaNZTM",), oid="FID")
SOILS = Layer("waipa-soil-class", "Waipā District Plan soil classes", WAIPA + "/WaipaDistrictPlan_Soil_Classes/FeatureServer/0",
              "Waipā District Council", WAIPA_LICENCE, "polygon", ("category",), (), oid="FID")
LAKE_NOTE = "Areas are lake catchments, not lake surfaces. Where units overlap the council gives rank 1 primacy over 2 and 3."
PLAN_NOTE = "A peat lake catchment is not proof of peat soil. The two are mapped separately."


def lake(record: Record) -> dict:
    return {"lake": record.need("FMU_LAKE_NAME").replace("_", " "), "lake_type": record.text("FMU_LAKE_TYPE"),
            "order_rank": record.number("ORDER_RANK"), "catchment_ha": record.number("AREA_HA"), "source_id": record.oid}


def catchment(record: Record) -> dict:
    return {"overlay": record.need("Name"), "catchment_ha": record.number("AreaHaNZTM"), "source_id": record.oid}


def soil(record: Record) -> dict:
    return {"soil_class": record.need("category"), "source_id": record.oid}


def at_point(point: tuple[float, float]) -> arcgis.Reply:
    spatial = arcgis.around(point)

    def ask(layer, parse, order=""):
        return layer, lambda: arcgis.select(arcgis.describe(layer), parse, spatial=spatial, order=order)

    reply = arcgis.gather([ask(LAKES, lake, "ORDER_RANK"), ask(CATCHMENTS, catchment), ask(SOILS, soil, "category DESC")],
                          SOURCE_URL, PUBLISHER, LICENCE)
    matches = {s["source"]: None if s.get("failed") else s["total_matches"] for s in reply.meta["sources"]}
    notes = []
    if matches[LAKES.key] == 0:
        notes.append("No lake management unit of the Waikato and Waipā river catchments covers this point.")
    if matches[SOILS.key] == 0:
        notes.append("The Waipā District Plan soil map does not cover this point, so its soil class is unknown here. "
                     "That does not mean 'not peat'. No other district's soil map is read here.")
    elif matches[CATCHMENTS.key] == 0 and matches[SOILS.key]:
        notes.append("Inside Waipā District, but not in one of the district plan's peat lake catchment areas.")
    if {r["soil_class"] for r in reply.rows if "soil_class" in r} >= {"Peat Soil", "Other Soil"}:
        notes.append("The district plan maps peat soil here. Its Peat Soil areas lie on top of Other Soil, so both are returned.")
    # The soil map covers the whole district, so it says whether the district plan applies.
    reply.meta["in_waipa_district_soil_map"] = None if matches[SOILS.key] is None else matches[SOILS.key] > 0
    reply.meta["notes"] += [*notes, LAKE_NOTE, PLAN_NOTE]
    return reply


def lakes(args) -> arcgis.Reply:
    words = [w for w in arcgis.plain(args.lake).split() if w not in ("lake", "lakes")] if args.lake is not None else []
    if args.lake is not None and not words:
        raise arcgis.InputError("--lake needs a name, for example Ngaroto")
    found = arcgis.select(arcgis.describe(LAKES), lake, order="FMU_LAKE_NAME")
    kind = arcgis.one_of("type", args.type, sorted({r["lake_type"] for r in found.rows if r["lake_type"]})) if args.type else None
    read = found.total
    found = arcgis.sift(found, lambda row: (not kind or row["lake_type"] == kind) and all(
        any(part.startswith(w) for part in arcgis.plain(row["lake"]).split()) for w in words), arcgis.PAGE)
    notes = [] if found.total else [f"None of the {read} published lake management units matched the name and type filters. A lake can be listed "
                                    "under another name, or be outside the Waikato and Waipā river catchments."]
    return arcgis.answer(found, [*notes, LAKE_NOTE])


def lookup(args) -> arcgis.Reply:
    if args.at:
        if args.type:
            raise arcgis.InputError("--type works with --lake or alone, not with --at")
        return at_point(args.at)
    if args.lake is None and not args.type:
        raise arcgis.InputError("give --at LAT,LON, --lake NAME or --type")
    return lakes(args)


def show(row: dict) -> str:
    if "soil_class" in row:
        return f"district plan soil: {row['soil_class']}"
    area = f"{row['catchment_ha']} ha" if row["catchment_ha"] is not None else "area not stated"
    if "overlay" in row:
        return f"district plan overlay: {row['overlay']} | {area}"
    return f"lake catchment: {row['lake']} | {row['lake_type'] or 'type not stated'} | rank {row['order_rank']} | {area}"


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--at", type=arcgis.latlon, metavar="LAT,LON", help="every catchment, overlay and soil class at this WGS84 point")
    where.add_argument("--lake", help="lake management units with this name, for example Ngaroto")
    parser.add_argument("--type", help="lake units of one type: Peat, Riverine, Volcanic or Dune")
    arcgis.add_output(parser, geojson=False)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
