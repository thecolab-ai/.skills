#!/usr/bin/env python3
"""Business locations that opened and closed in New Zealand, by district or region and industry."""
from __future__ import annotations

import argparse
import sys

import figurenz
from figurenz import Dim, Table
from tablekit import InputError

PUBLISHER = "Stats NZ, republished by Figure.NZ"
FOOD = "Accommodation and food services"
EVENT = Dim("event", "Event", help="openings or closures (Stats NZ says births and deaths)",
            aliases={"opening": "Birth", "openings": "Birth", "opened": "Birth", "births": "Birth", "closure": "Death", "closures": "Death",
                     "closed": "Death", "closings": "Death", "deaths": "Death"})
INDUSTRY = Dim("industry", "Industry", "Industry Code", default="Total all industries", loose=True, help="industry, its ANZSIC letter, or all",
               aliases={"total": "Total all industries", "all industries": "Total all industries", "hospitality": FOOD, "cafes": FOOD,
                        "restaurants": FOOD, "cafes and restaurants": FOOD, "shops": "Retail trade", "farming": "Agriculture, forestry and fishing",
                        "building": "Construction", "health": "Health care and social assistance"})
MEASURE = Dim("measure", "Measure", default="Geographic Units", help="locations, or employees",
              aliases={"locations": "Geographic Units", "businesses": "Geographic Units", "units": "Geographic Units",
                       "employees": "Employee Count", "jobs": "Employee Count", "staff": "Employee Count"})
COUNTRY = {"NZ": "New Zealand", "Aotearoa": "New Zealand", "national": "New Zealand"}
NOTES = ["Counts of locations (geographic units), not companies. A chain that opens three shops has three openings.",
         "Openings and closures leave out mergers, takeovers, restructuring and short breaks. A closure is not necessarily a business failure.",
         "Businesses below about $30,000 of GST turnover a year are mostly left out. Counts are rounded, and recent years get revised.",
         "Stats NZ warns that figures for one industry in one district are rough: its register is designed for national figures."]


def table(slug: str, title: str, place: Dim, rows: int, size: int) -> Table:
    return Table(search="births and deaths", title=title, slug=slug, provider="Stats NZ", year="Year ended February",
                 period=lambda year: f"year ended February {year}", ends=(2, 31, 0), due=21, min_rows=rows, max_bytes=size,
                 dims=[place, EVENT, INDUSTRY, MEASURE], notes=NOTES)


TABLES = {
    "area": table("EnyQ08QUJe57D9zc", r"Business - Births and deaths of geographic units by territorial authority and industry \d{4}\D\d{4}",
                  Dim("area", "Territorial authority", "Territorial authority Code", default="New Zealand", aliases=COUNTRY,
                      help="a district or city, or all"), 100_000, 30_000_000),
    "region": table("OWBRpnm0Fj6WD6Yn", r"Business - Births and deaths of geographic units by region and industry \d{4}\D\d{4}",
                    Dim("region", "Region", "Region Code", aliases=COUNTRY, help="a region, or all"), 28_000, 12_000_000),
}


def route(args: argparse.Namespace) -> str:
    if args.command == "options":
        return "region" if args.regions else "area"
    if args.area is not None and args.region is not None:
        raise InputError("use --area for a district or city, or --region for a region, not both")
    return "region" if args.region is not None else "area"


def extra(parser: argparse.ArgumentParser, command: str) -> None:
    if command == "options":
        parser.add_argument("--regions", action="store_true", help="list the regions instead of the districts and cities")


def main(argv: list[str] | None = None) -> int:
    return figurenz.main(sys.argv[1:] if argv is None else argv, tables=TABLES, publisher=PUBLISHER, route=route, extra=extra,
                         about="Business locations that opened and closed in New Zealand, by district or region, industry and year.")


if __name__ == "__main__":
    raise SystemExit(main())
