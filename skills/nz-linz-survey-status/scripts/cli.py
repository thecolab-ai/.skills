#!/usr/bin/env python3
"""Aerial photo and LiDAR surveys that LINZ lists for a place: contracted, in progress and published."""
# Every answer carries source_url, publisher, licence, latest_data and retrieved_at: see arcgis.gather().
from __future__ import annotations

import re

import arcgis
from arcgis import Layer, Parser, Record

SERVICES = "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services"
SOURCE_URL = SERVICES + "/NZ_Imagery_Survey_Status_View/FeatureServer/0"
PUBLISHER = "Toitū Te Whenua Land Information New Zealand"
LICENCE = "Toitū Te Whenua Land Information New Zealand, CC BY 4.0. Also credit the licensor of each survey."
CONTRACTS = Layer("imagery-projects", "LINZ aerial imagery projects", SOURCE_URL, PUBLISHER, LICENCE, "polygon",
                  ("title", "status", "eta"), ("gsd", "season", "last_updated", "supplier", "licensor"))
PUBLISHED = Layer("published-imagery", "LINZ published aerial imagery", SERVICES + "/NZ_Imagery_Survey_Index_view/FeatureServer/0",
                  PUBLISHER, LICENCE, "polygon", ("name", "flown_from", "flown_to"),
                  ("ground_sample_distance", "supplier", "licensor", "lds_url", "basemaps_url"))
LIDAR = Layer("lidar", "LINZ LiDAR elevation surveys", SERVICES + "/Elevation_Surveys_Map/FeatureServer/0", PUBLISHER, LICENCE,
              "polygon", ("name", "Status", "ETA"),
              ("flown_from", "flown_to", "point_dens", "vertical_d", "supplier", "licensor", "DEM_URL", "DSM_URL", "PC_URL"), oid="FID")
NOTE = "Release quarters are LINZ estimates. An area with no project listed may still be planned: only surveys LINZ has mapped are shown."


def day(record: Record, name: str) -> str | None:
    """Flight dates are published as text. Anything that is not a plain date is passed on with a remark."""
    value = record.text(name)
    if value and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        record.issues.append(f"{name} is not a plain date")
    return value


def stated(record: Record, name: str) -> str | None:
    value = record.text(name)
    return None if value and value.casefold() in ("n/a", "na", "-") else value


def link(record: Record, name: str) -> str | None:
    value = record.text(name)
    return value if value and value.startswith("https://") else None


def contract(record: Record) -> dict:
    updated = record.when("last_updated")
    return {"name": record.need("title"), "survey_status": record.need("status"), "expected_release": stated(record, "eta"),
            "season": record.text("season"), "ground_sample_distance_m": record.number("gsd"), "supplier": stated(record, "supplier"),
            "licensor": stated(record, "licensor"), "record_updated": updated.isoformat(timespec="seconds") if updated else None,
            "source_id": record.oid}


def published(record: Record) -> dict:
    return {"name": record.need("name"), "flown_from": day(record, "flown_from"), "flown_to": day(record, "flown_to"),
            "ground_sample_distance_m": record.number("ground_sample_distance"), "supplier": stated(record, "supplier"),
            "licensor": stated(record, "licensor"), "download": link(record, "lds_url"), "view": link(record, "basemaps_url"),
            "source_id": record.oid}


def lidar(record: Record) -> dict:
    return {"name": record.need("name"), "survey_status": record.need("Status"), "expected_release": stated(record, "ETA"),
            "flown_from": day(record, "flown_from"), "flown_to": day(record, "flown_to"), "point_density": stated(record, "point_dens"),
            "vertical_datum": stated(record, "vertical_d"), "supplier": stated(record, "supplier"), "licensor": stated(record, "licensor"),
            "terrain_model": link(record, "DEM_URL"), "surface_model": link(record, "DSM_URL"), "point_cloud": link(record, "PC_URL"),
            "source_id": record.oid}


KINDS = {"projects": (CONTRACTS, contract, "title"), "imagery": (PUBLISHED, published, "flown_to DESC"),
         "lidar": (LIDAR, lidar, "flown_to DESC")}


def lookup(args) -> arcgis.Reply:
    if not (args.at or args.name):
        raise arcgis.InputError("give --at LAT,LON or --name")
    words = arcgis.plain(args.name).split() if args.name else []
    if args.name and not words:
        raise arcgis.InputError("--name has no letters or digits to search for")
    spatial = arcgis.around(args.at) if args.at else {}

    def ask(layer, parse, order):
        def go() -> arcgis.Found:
            found = arcgis.select(arcgis.describe(layer), parse, spatial=spatial, order=order)
            return arcgis.sift(found, lambda row: all(any(part.startswith(w) for part in arcgis.plain(row["name"]).split()) for w in words), args.limit)
        return go

    chosen = [args.kind] if args.kind else list(KINDS)
    reply = arcgis.gather([(KINDS[k][0], ask(*KINDS[k])) for k in chosen], SOURCE_URL, PUBLISHER, LICENCE, [NOTE])
    empty = [s["title"] for s in reply.meta["sources"] if not s.get("failed") and not s["total_matches"]]
    if empty:
        reply.meta["notes"].insert(0, f"Nothing listed for this question in: {', '.join(empty)}.")
    return reply


def show(row: dict) -> str:
    if row["source"] == "published-imagery":
        text = f"photos | {row['name']} | flown {row['flown_from']} to {row['flown_to']} | {row['ground_sample_distance_m'] or 'unknown'} m pixels"
    elif row["source"] == "lidar":
        flown = f"flown {row['flown_from']} to {row['flown_to']}" if row["flown_from"] else f"expected release {row['expected_release'] or 'not stated'}"
        text = f"LiDAR | {row['name']} | {row['survey_status']} | {flown} | {row['point_density'] or 'density not stated'}"
    else:
        text = (f"photo project | {row['name']} | {row['survey_status']} | season {row['season'] or 'not stated'} | "
                f"expected release {row['expected_release'] or 'not stated'} | updated {row['record_updated'] or 'not stated'}")
    return text + f" | licensor {row['licensor'] or 'not stated'}" + (f" | {row['download']}" if row.get("download") else "")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--at", type=arcgis.latlon, metavar="LAT,LON", help="surveys that cover this WGS84 point")
    where.add_argument("--name", help="surveys whose published name has these words, for example Marlborough")
    parser.add_argument("--kind", choices=tuple(KINDS), help="only photo projects, published imagery or LiDAR (default: all three)")
    parser.add_argument("--limit", type=arcgis.whole_number(1, 500), default=50, help="records from each list (default 50)")
    arcgis.add_output(parser, geojson=False)
    return arcgis.run(parser, lookup, show, SOURCE_URL, PUBLISHER, argv, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
