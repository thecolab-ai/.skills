#!/usr/bin/env python3
"""Road sections on NZTA's published full High Productivity Motor Vehicle (HPMV) network."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.answer().
from __future__ import annotations

import re

import arcgis
from arcgis import Layer, Parser, Record

SOURCE_URL = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/Freight_HighProductivityMotorVehicleRoutes_MOUAgreed/FeatureServer"
PUBLISHER = "NZ Transport Agency Waka Kotahi"
LICENCE = ("Crown Copyright: New Zealand Transport Agency 2024. May be passed on. "
           "Say when it was acquired and that it may now be out of date.")
FIELDS = ("fullRoadName", "routeExtent", "roadControllingAuthority", "MOUStatus")
MORE = ("comments", "routeName", "roadType")
HIGHWAYS = Layer("state-highway", "HPMV state highway sections", SOURCE_URL + "/0", PUBLISHER, LICENCE, "line", FIELDS, MORE,
                 stale_after_days=75)
ROADS = Layer("local-road", "HPMV local road sections", SOURCE_URL + "/1", PUBLISHER, LICENCE, "line", FIELDS, MORE,
              stale_after_days=75)
NOTE = ("Published full HPMV network only. A road that is not listed is not shown to be closed to HPMVs, "
        "and a listing is not a permit. Read every comment: some sections carry limits.")


def section(record: Record) -> dict:
    return {"road": record.need("fullRoadName"), "extent": record.text("routeExtent"),
            "comments": record.text("comments"), "mou_status": record.coded("MOUStatus"),
            "road_controlling_authority": record.text("roadControllingAuthority"),
            "road_type": record.text("roadType"), "map_box": record.box(),
            "source_id": record.oid}


def highway_prefixes(given: str) -> list[str]:
    """SH5 is published as 005-..., SH1N as 01N-..., SH29A as 29A-..."""
    match = re.fullmatch(r"(?:STATE HIGHWAY|SH)?\s*0*(\d{1,2})\s*([A-Z]?)", given.strip().upper())
    if not match or match[1] == "0":
        raise arcgis.InputError(f"unknown highway {given!r}. Use a state highway number such as 5, 1N or 29A")
    number, letter = match.groups()
    if letter:
        return [number.zfill(2) + letter]
    return ["01N", "01S"] if number == "1" else [number.zfill(3)]


def answer(layer: Layer, where: str, args, notes: list[str], **extra) -> arcgis.Reply:
    info = arcgis.describe(layer)
    found = arcgis.select(info, section, where=where, spatial=arcgis.area_of(args), order="fullRoadName", limit=args.limit,
                          offset=args.offset, geojson=args.format == "geojson", box=True)
    other = sorted({r["mou_status"] or "not stated" for r in found.rows} - {"MOU Agreed"})
    if other:
        notes.append(f"Not every section here is agreed. Statuses include: {', '.join(other)}.")
    if not found.total:
        notes.append("The source lists no section for this question.")
    return arcgis.answer(found, [*notes, NOTE], **extra)


def road(args) -> arcgis.Reply:
    if not (args.name or args.council or args.near or args.bbox):
        raise arcgis.InputError("give a road name, --council, --near or --bbox")
    clauses, notes, extra = ["1=1"], [], {}
    if args.council:
        councils, _ = arcgis.distinct(ROADS, "roadControllingAuthority")
        council = arcgis.one_of("council", args.council, councils)
        clauses.append(f"roadControllingAuthority = {arcgis.quote(council)}")
        extra["council"] = council
    if args.name:
        names = arcgis.road_names(ROADS, "fullRoadName", args.name, " AND ".join(clauses))
        extra["matched_road_names"] = names
        clauses.append(f"fullRoadName IN ({','.join(map(arcgis.quote, names))})" if names else "1=0")
        if len(names) > 1:
            notes.append(f"{len(names)} published road names match {args.name!r}. Check the council of each.")
    return answer(ROADS, " AND ".join(clauses), args, notes, **extra)


def highway(args) -> arcgis.Reply:
    if not (args.number or args.name or args.near or args.bbox):
        raise arcgis.InputError("give a highway number, --name, --near or --bbox")
    clauses, extra = ["1=1"], {}
    if args.number:
        prefixes = highway_prefixes(args.number)
        extra["highway_codes"] = prefixes
        clauses.append("(" + " OR ".join(f"fullRoadName LIKE '{p}{mark}%'" for p in prefixes for mark in "-/") + ")")
    if args.name:
        names = arcgis.road_names(HIGHWAYS, "fullRoadName", args.name, " AND ".join(clauses))
        extra["matched_road_names"] = names
        clauses.append(f"fullRoadName IN ({','.join(map(arcgis.quote, names))})" if names else "1=0")
    return answer(HIGHWAYS, " AND ".join(clauses), args,
                  ["State highway sections are published as location codes: highway, reference station, then ramp or direction."], **extra)


def show(row: dict) -> str:
    text = (f"{row['road']} | {row['extent'] or 'extent not stated'} | {row['road_controlling_authority']} | {row['mou_status']}"
            f" | {arcgis.show_box(row['map_box'])}")
    return text + (f" | COMMENT: {row['comments']}" if row["comments"] else "")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    one = sub.add_parser("road", help="council roads, by name, council or place")
    one.add_argument("name", nargs="?", help="whole words of the road name, any case, Rd or Road")
    one.add_argument("--council", help="road controlling authority, for example Hamilton")
    one.set_defaults(handle=road)
    two = sub.add_parser("highway", help="state highways, by number or place")
    two.add_argument("number", nargs="?", help="for example 5, 1N or 29A. 1 means both 1N and 1S")
    two.add_argument("--name", help="for the few sections published under a name, such as Waikato Expressway")
    two.set_defaults(handle=highway)
    for command in (one, two):
        arcgis.add_area(command, 500)
        arcgis.add_paging(command)
        arcgis.add_output(command)
    return arcgis.run(parser, lambda args: args.handle(args), show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
