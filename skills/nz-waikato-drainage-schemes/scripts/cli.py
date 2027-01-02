#!/usr/bin/env python3
"""Waikato Regional Council land drainage schemes, rating classes and drains at a place or in a district."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.gather().
from __future__ import annotations

import re

import arcgis
from arcgis import Layer, Parser, Record

SERVICES = "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services"
SOURCE_URL = SERVICES + "/WDP_RACS_LDS_SCHEME/FeatureServer/0"
PUBLISHER = "Waikato Regional Council"
LICENCE = "CC BY 4.0. Credit Waikato Regional Council."
SCHEMES = Layer("scheme", "Land drainage scheme areas", SOURCE_URL, PUBLISHER, LICENCE, "polygon",
                ("DISTRICT_NAME", "DRAINAGE_SCHEME"), ("PURPOSE", "AREA_HA"))
RATINGS = Layer("rating-class", "Land drainage rating differentials", SERVICES + "/WDP_RATING_LDS_DIFFERENTIAL/FeatureServer/0",
                PUBLISHER, LICENCE, "polygon", ("DISTRICT_NAME", "LEGACY_CLASS_TYPE", "RATING_NOTE"), ("RATE_TYPE", "PURPOSE"))
DRAINS = Layer("drain", "Council drains", SERVICES + "/WDP_RACS_LDS_DRAIN/FeatureServer/0", PUBLISHER, LICENCE, "line",
               ("ASSET_ID", "STATUS", "SUBDIVISION"), ("DRAIN_NUMBER", "DRAINAGE_SCHEME", "PURPOSE", "LENGTH_M", "ASSET_DESCRIPTION"))
NOTE = ("Only drainage schemes run by Waikato Regional Council. Private drains, district council drains and river schemes are not here. "
        "The records hold no dollar rates and nothing on a drain's condition or upkeep.")


def stated(record: Record, name: str) -> str | None:
    """The source writes "None" and "NOT SPECIFIED" where it has nothing to say."""
    value = record.text(name)
    return None if value and value.casefold() in ("none", "not specified") else value


def short(name: str) -> str:
    return re.sub(r"^\d+\)\s*", "", name)


def scheme(record: Record) -> dict:
    return {"district": short(record.need("DISTRICT_NAME")), "scheme": record.need("DRAINAGE_SCHEME"),
            "purpose": stated(record, "PURPOSE"), "area_ha": record.number("AREA_HA"), "source_id": record.oid}


def rating(record: Record) -> dict:
    return {"rating_district": record.need("DISTRICT_NAME"), "rating_class": record.text("LEGACY_CLASS_TYPE"),
            "rate_type": record.text("RATE_TYPE"), "purpose": stated(record, "PURPOSE"),
            "rating_note": stated(record, "RATING_NOTE"), "source_id": record.oid}


def drain(record: Record) -> dict:
    length = record.number("LENGTH_M")
    if length == 0:  # drains with a mapped line but no recorded length
        record.issues.append("published length is 0")
        length = None
    # The description often holds a landowner's name, so only its one administrative remark is passed on.
    remark = arcgis.plain(record.text("ASSET_DESCRIPTION"))
    return {"asset_id": record.number("ASSET_ID"), "drain_number": record.number("DRAIN_NUMBER"),
            "district": short(record.need("SUBDIVISION")), "scheme": record.text("DRAINAGE_SCHEME"),
            "purpose": stated(record, "PURPOSE"), "asset_state": record.need("STATUS"), "length_m": length,
            "remark": "Not currently administered by council" if "not currently administered" in remark else None,
            "map_box": record.box(), "source_id": record.oid}


def at_point(args) -> arcgis.Reply:
    radius = args.radius_m or 200

    def ask(layer, parse, reach=0, order="", box=False):
        return layer, lambda: arcgis.select(arcgis.describe(layer), parse, spatial=arcgis.around(args.at, reach), order=order,
                                            limit=args.limit, box=box)

    reply = arcgis.gather([ask(SCHEMES, scheme), ask(RATINGS, rating), ask(DRAINS, drain, radius, "SUBDIVISION,DRAIN_NUMBER", True)],
                          SOURCE_URL, PUBLISHER, LICENCE, drain_radius_m=radius)
    nothing = {SCHEMES.key: "This point is not in a mapped council drainage scheme area.",
               RATINGS.key: "No drainage rating class is mapped at this point.",
               DRAINS.key: f"No council drain is mapped within {radius} m of this point."}
    reply.meta["notes"] += [nothing[s["source"]] for s in reply.meta["sources"] if not s.get("failed") and not s["total_matches"]]
    if any(r["source"] == RATINGS.key for r in reply.rows):
        reply.meta["notes"].append("The rating map has its own district names, which can differ from the scheme's. Both are as published.")
    reply.meta["notes"].append(NOTE)
    return reply


def by_district(args) -> arcgis.Reply:
    published = [str(v) for v in arcgis.distinct(SCHEMES, "DISTRICT_NAME")[0]]
    name = arcgis.one_of("district", args.district, published, lambda v: arcgis.plain(short(v)))
    where = f"= {arcgis.quote(name)}"

    def ask(layer, parse, field, order="", box=False):
        return layer, lambda: arcgis.select(arcgis.describe(layer), parse, where=f"{field} {where}", order=order, limit=args.limit, box=box)

    reply = arcgis.gather([ask(SCHEMES, scheme, "DISTRICT_NAME"), ask(DRAINS, drain, "SUBDIVISION", "DRAIN_NUMBER", True)],
                          SOURCE_URL, PUBLISHER, LICENCE, [NOTE], district=name)
    if any(s["source"] == DRAINS.key and not s.get("failed") and not s["total_matches"] for s in reply.meta["sources"]):
        reply.meta["notes"].insert(0, "The source lists no drains under this district.")
    return reply


def lookup(args) -> arcgis.Reply:
    if args.radius_m is not None and not args.at:
        raise arcgis.InputError("--radius-m only works with --at")
    if args.at:
        return at_point(args)
    if args.district is not None:
        return by_district(args)
    if args.list:
        found = arcgis.select(arcgis.describe(SCHEMES), scheme, order="DRAINAGE_SCHEME,DISTRICT_NAME", limit=args.limit)
        return arcgis.answer(found, [NOTE])
    raise arcgis.InputError("give --at LAT,LON, --district NAME or --list")


def show(row: dict) -> str:
    if "rating_district" in row:
        return (f"rating class {row['rating_class'] or 'not stated'} | {row['rating_district']} | rate type {row['rate_type'] or 'not stated'} | "
                f"{row['purpose'] or 'purpose not stated'}" + (f" | NOTE: {row['rating_note']}" if row["rating_note"] else ""))
    if "asset_id" in row:
        return (f"drain {row['drain_number'] if row['drain_number'] is not None else '(no number)'} | asset {row['asset_id']} | {row['district']} | "
                f"{row['asset_state']} | {'length not stated' if row['length_m'] is None else str(row['length_m']) + ' m'} | "
                f"{arcgis.show_box(row['map_box'])}" + (f" | {row['remark']}" if row["remark"] else ""))
    return f"scheme area {row['district']} | {row['scheme']} scheme | {row['area_ha']} ha | {row['purpose'] or 'purpose not stated'}"


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--at", type=arcgis.latlon, metavar="LAT,LON", help="scheme, rating class and nearby drains at this WGS84 point")
    where.add_argument("--district", help="one drainage district and its drains, for example Hautapu")
    where.add_argument("--list", action="store_true", help="list drainage districts up to --limit")
    parser.add_argument("--radius-m", type=arcgis.whole_number(1, 5000), help="metres around --at to look for drains (default 200)")
    parser.add_argument("--limit", type=arcgis.whole_number(1, arcgis.MAX_LIMIT), default=100, help="records from each list (default 100)")
    arcgis.add_output(parser, geojson=False)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
