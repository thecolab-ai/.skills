#!/usr/bin/env python3
"""Surface and width of council road sections, as councils supply them to NZTA's national road dataset."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.answer().
from __future__ import annotations

import arcgis
from arcgis import Layer, Parser, Record

SOURCE_URL = ("https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/"
              "National_Road_Centreline_Road_Controlling_Authority_data/FeatureServer/0")
PUBLISHER = "NZ Transport Agency Waka Kotahi, from council road records"
LICENCE = "CC BY 4.0. Credit Waka Kotahi NZ Transport Agency and the council."
SECTIONS = Layer("road-sections", "National road controlling authority data", SOURCE_URL, PUBLISHER, LICENCE, "ends",
                 ("TAName", "assetRCAID", "fullRoadName", "carriagewayStart", "carriagewayEnd", "surfaceType", "width"),
                 ("startName", "endName", "ONRCClass", "alphaModifiedDate", "assetRoadID"), stale_after_days=75)
# Retired records stay in the source. The first name is a separate copy of the state highway network, and the second has no surfaces.
CURRENT = "retiredDate > CURRENT_TIMESTAMP AND TAName NOT IN ('RAMM StateHighways','ONF DOC NZ')"
HIGHWAY = ("(assetRCAID IN ('Crown','NZTA','NZ Transport Agency','Transit New Zealand','Transit NZ','Transit') "
           "OR fullRoadName LIKE 'STATE HIGHWAY%')")
NOTE = ("Council asset records, not a report on the road today. Some councils and some sections are missing from the dataset, "
        "so a road that is not listed can still exist.")


def ends(record: Record) -> tuple[dict | None, dict | None]:
    """The published start and end point of the section."""
    geometry = record.geometry if isinstance(record.geometry, dict) else {}
    spots = geometry.get("points", geometry.get("coordinates"))
    if not isinstance(spots, list) or not spots or not all(map(arcgis.is_position, spots)):
        record.issues.append("no usable start and end point")
        return None, None
    first, last = ({"latitude": round(p[1], 6), "longitude": round(p[0], 6)} for p in (spots[0], spots[-1]))
    return first, last


def section(record: Record) -> dict:
    start, end = ends(record)
    surface = record.text("surfaceType")
    if surface is None:
        record.issues.append("surface not stated")
    width = record.number("width")
    if width is not None and width <= 0:
        record.issues.append(f"published width {width} m is not usable")
        width = None
    return {"road": record.need("fullRoadName"), "council": record.need("TAName"), "surface": surface, "width_m": width,
            "from_m": record.number("carriagewayStart"), "to_m": record.number("carriagewayEnd"),
            "from_name": record.text("startName"), "to_name": record.text("endName"), "start": start, "end": end,
            "managed_by": record.text("assetRCAID"), "road_class": record.text("ONRCClass"),
            "record_modified": record.date("alphaModifiedDate"), "road_id": record.number("assetRoadID"), "source_id": record.oid}


def council_name(value: str) -> str:
    return arcgis.plain(value).replace("whanganui", "wanganui")


def lookup(args) -> arcgis.Reply:
    if not (args.road or args.council or args.near or args.bbox):
        raise arcgis.InputError("give --road, --council, --near or --bbox")
    clauses, notes, extra = [CURRENT], [], {}
    if args.council:
        listed = arcgis.distinct(SECTIONS, "TAName", CURRENT)[0]
        try:
            extra["council"] = arcgis.one_of("council", args.council, listed, council_name)
        except arcgis.InputError as exc:
            raise arcgis.InputError(f"{exc}. Not every council is in this dataset") from exc
        clauses.append(f"TAName = {arcgis.quote(extra['council'])}")
    if args.surface is not None:
        surfaces = arcgis.distinct(SECTIONS, "surfaceType", CURRENT)[0]
        surface = next((name for name in surfaces if arcgis.plain(name) == arcgis.plain(args.surface)), None)
        if surface is None:
            raise arcgis.InputError(f"unknown surface {args.surface!r}. The source lists: {', '.join(surfaces)}")
        clauses.append(f"surfaceType = {arcgis.quote(surface)}")
    if args.road:
        # The name is matched without the surface filter, so that "no unsealed part" and "no such road" stay apart.
        names = arcgis.road_names(SECTIONS, "fullRoadName", args.road, " AND ".join(clauses[:2 if args.council else 1]))
        extra["matched_road_names"] = names
        clauses.append(f"fullRoadName IN ({','.join(map(arcgis.quote, names))})" if names else "1=0")
        if len(names) > 1:
            notes.append(f"{len(names)} published road names match {args.road!r}.")
        if not names:
            notes.append(f"No road named {args.road!r} is in the dataset for this question.")
        elif args.surface and not args.near and not args.bbox:
            notes.append("The road is in the dataset. Only sections with the asked surface are shown.")
    spatial = arcgis.area_of(args)
    wide = " AND ".join(clauses)
    where = wide if args.include_highways else f"{wide} AND NOT {HIGHWAY}"
    info = arcgis.describe(SECTIONS)
    order = "TAName,fullRoadName,assetRoadID,carriagewayStart" if "assetRoadID" in info.fields else "TAName,fullRoadName,carriagewayStart"
    found = arcgis.select(info, section, where=where, spatial=spatial,
                          order=order, limit=args.limit, offset=args.offset,
                          geojson=args.format == "geojson", box=True)
    if not args.include_highways and "1=0" not in clauses:
        hidden = arcgis.count(SECTIONS, f"{wide} AND {HIGHWAY}", spatial)
        extra["highway_sections_left_out"] = hidden
        if hidden:
            notes.append(f"{hidden} matching section(s) recorded as Crown, NZTA or state highway are left out. Add --include-highways to see them.")
    if len({row["council"] for row in found.rows}) > 1 and args.road:
        notes.append("Several councils have a road of this name. Check the council of each section, or add --council.")
    if spatial:
        notes.append("Only the start and end points of sections are published, so a section that passes through the area can be missed.")
    return arcgis.answer(found, [*notes, NOTE], **extra)


def show(row: dict) -> str:
    width = f"{row['width_m']} m wide" if row["width_m"] is not None else "width not stated"
    ends_named = f" ({row['from_name'] or '?'} to {row['to_name'] or '?'})"
    return (f"{row['road']}, {row['council']} | {row['from_m']} to {row['to_m']} m{ends_named} | "
            f"{row['surface'] or 'surface not stated'} | {width} | managed by {row['managed_by'] or 'not stated'} | "
            f"record of {row['record_modified'] or 'unknown date'}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--road", help="whole words of the road name, any case, Rd or Road")
    parser.add_argument("--council", help="district or city, for example Whakatane")
    parser.add_argument("--surface", help="only one surface, for example unsealed")
    parser.add_argument("--include-highways", action="store_true", help="also show sections recorded as Crown, NZTA or state highway")
    arcgis.add_area(parser, 1000)
    arcgis.add_paging(parser)
    arcgis.add_output(parser)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
