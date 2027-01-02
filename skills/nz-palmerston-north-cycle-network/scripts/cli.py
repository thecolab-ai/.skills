#!/usr/bin/env python3
"""Cycle lanes, shared paths and quiet streets on Palmerston North City Council's cycle network, existing and proposed."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.answer().
from __future__ import annotations

import arcgis
from arcgis import Layer, Parser, Record

SOURCE_URL = "https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/TRANSPORT_CYCLENETWORK/FeatureServer/0"
PUBLISHER = "Palmerston North City Council"
LICENCE = "CC BY 4.0. Credit Palmerston North City Council."
NETWORK = Layer("sections", "Palmerston North cycle network", SOURCE_URL, PUBLISHER, LICENCE, "line",
                ("ROAD_NAME", "STATUS", "FAC_TYPE_DESC", "MAP_SYMBOLOGY", "START_LOC", "END_LOC"),
                ("COMMENTS", "CONDITION_STATUS", "Shape__Length"), stale_after_days=60,
                edit_note="when the council's copy was last refreshed, which happens about daily, not when a section was checked or built")
STATUSES = ["Existing", "Proposed"]


def section(record: Record) -> dict:
    row = {"road_name": record.text("ROAD_NAME"), "from": record.text("START_LOC"), "to": record.text("END_LOC"),
           "status": record.need("STATUS"), "facility": record.text("FAC_TYPE_DESC"), "map_class": record.text("MAP_SYMBOLOGY"),
           "length_m": record.number("Shape__Length"), "condition": record.text("CONDITION_STATUS"),
           "council_comment": record.text("COMMENTS")}
    if row["length_m"] is not None:
        row["length_m"] = round(row["length_m"], 1)
    if row["road_name"] is None:
        record.issues.append("the source gives no road or path name")
    if row["status"] not in STATUSES:
        record.issues.append(f"status {row['status']!r} is new to this skill")
    return row | {"map_box": record.box(), "source_id": record.oid}


def lookup(args) -> arcgis.Reply:
    if args.street is None and not (args.status or args.type or args.near or args.bbox or args.needs_upgrading or args.all):
        raise arcgis.InputError("give --street NAME, --status, --type, --needs-upgrading, --near LAT,LON, --bbox or --all")
    wanted = arcgis.road_words(args.street) if args.street is not None else None
    if wanted == []:
        raise arcgis.InputError("--street needs a name, for example Ruahine St")
    spatial = arcgis.area_of(args)
    info = arcgis.describe(NETWORK)
    kind = None
    if args.type is not None:
        if not args.type.strip():
            raise arcgis.InputError("--type needs a map class")
        classes, whole = arcgis.distinct(NETWORK, "MAP_SYMBOLOGY")
        if not whole:
            raise arcgis.SourceChanged("The source returned an incomplete list of map classes")
        if classes or arcgis.count(NETWORK, "1=1", {}):
            kind = arcgis.one_of("type", args.type, classes)
    found = arcgis.select(info, section, spatial=spatial, order="ROAD_NAME", box=True, geojson=args.format == "geojson")
    read = found.total
    if args.type is not None and kind is None and read:
        raise arcgis.SourceChanged("The source added sections during the lookup")
    found = arcgis.sift(found, lambda r: (wanted is None or arcgis.has_words(r["road_name"], wanted))
                        and (not args.status or arcgis.plain(r["status"]) == args.status) and (not kind or r["map_class"] == kind)
                        and (not args.needs_upgrading or r["condition"] == "Needs upgrading"), args.limit, args.offset)
    notes = []
    if not found.total:
        notes.append(f"None of the {read} network sections read for this question matches. A street can still have cycling features that this layer does not hold.")
    if any(r["status"] == "Proposed" for r in found.rows):
        notes.append("Proposed sections are plans, not existing facilities. The layer gives no building date for them.")
    if any(r["council_comment"] for r in found.rows):
        notes.append("Council comments are undated working notes, and some are years old.")
    return arcgis.answer(found, notes)


def show(row: dict) -> str:
    ends = f"{row['from'] or '(start not stated)'} to {row['to'] or '(end not stated)'}" if row["from"] or row["to"] else "ends not stated"
    text = f"{row['road_name'] or '(no name)'}, {ends} | {row['status'].upper()} | {row['facility'] or row['map_class'] or 'type not stated'}"
    text += f" | {row['length_m']} m" if row["length_m"] is not None else ""
    text += f" | {row['condition']}" if row["condition"] else ""
    return text + (f" | council comment: {row['council_comment']}" if row["council_comment"] else "")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--street", help="road or path name, for example 'Ruahine St' or 'Mangaone Path'")
    parser.add_argument("--status", type=str.lower, choices=[s.lower() for s in STATUSES], help="existing or proposed sections only")
    parser.add_argument("--type", help="map class, for example 'Shared path', 'Cycle lane' or 'Separated cycle lane'")
    parser.add_argument("--needs-upgrading", action="store_true", help="sections the council marks as needing an upgrade")
    parser.add_argument("--all", action="store_true", help="the whole network")
    arcgis.add_area(parser, 500, 10000)
    arcgis.add_paging(parser)
    arcgis.add_output(parser)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
