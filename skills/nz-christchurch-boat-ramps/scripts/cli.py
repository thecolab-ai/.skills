#!/usr/bin/env python3
"""Find boat ramps and slipways around Christchurch and Banks Peninsula."""
from __future__ import annotations

import re

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Structure/FeatureServer/0",
    page="https://www.arcgis.com/home/item.html?id=addeaeb8964443f79385f24d0dead38a",
    publisher="Christchurch City Council", key="BoatRampID",
    columns={"ramp_id": ("BoatRampID", "count"), "site": ("SiteName", "text"), "description": ("AssetLongDescription", "text"),
             "comment": ("Comment", "text"), "type": ("Type", "text"), "material": ("Construction", "text"), "length_m": ("Length", "amount"),
             "width_m": ("Width", "amount"), "service_status": ("ServiceStatus", "text"), "ownership": ("Ownership", "text"),
             "owner_type": ("OwnerType", "text"), "surveyed": ("SurveyDate", "past_day")},
    required=("site", "service_status"), changed="SurveyDate",
    changed_means="newest ramp survey. The council publishes no edit date for these", stale_days=365)
NOTES = ("This is the council's asset register. It does not show whether a ramp is open, safe or deep enough today, or who may use it. "
         "Some records are small ramps for dinghies or kayaks, or historic ones.",
         "A ramp with ownership Private belongs to a club or another owner.")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--name", help='words in the site or description, such as "Akaroa", "Purau" or "Lyttelton"')
    parser.add_argument("--material", help='material, such as "Concrete" or "Wood"')
    parser.add_argument("--council-owned", action="store_true", help="leave out ramps that a club or another owner holds")
    parser.add_argument("--include-out-of-service", action="store_true", help="also list ramps that are not In Service")
    gis.add_place(parser, radius=5000)
    gis.add_paging(parser)
    return parser


def site_name(row):
    return re.sub(r"^[A-Z]+_\d+\s*-\s*", "", row["site"])


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=50_000)
    extra, notes = {}, NOTES
    material = gis.choose(args.material, gis.distinct(LAYER.url, "Construction"), "material") if args.material is not None else None
    if material:
        extra["materials_matched"] = material
    found = gis.read(LAYER, area=area)
    rows = found.rows
    for row in rows:
        row["site"] = site_name(row)
        for name in ("length_m", "width_m"):
            if row[name] == 0:  # not measured
                row[name] = None
                row.setdefault("source_errors", {})[name] = "0"
    if args.name is not None:
        words = gis.fold(args.name)
        if not words:
            raise gis.InvalidInput("--name needs letters")
        def matches(row):
            return any(words in gis.fold(value) for value in (site_name(row), row["description"], row["comment"]))

        rows = [r for r in rows if matches(r)]
        register = gis.read(LAYER, shapes=False) if area and not rows else found
        if not rows and not any(map(matches, register.rows)):
            if register.warnings:
                raise ValueError("the incomplete ramp register cannot verify this name")
            sites = sorted({site_name(r) for r in register.rows})
            raise gis.InvalidInput(f"no recorded ramp has {args.name!r} in its site or description. The council names most sites by street, "
                                   f"so try --address or --lat and --lon. Sites: {'; '.join(sites)}")
        notes += ("A name search finds only ramps whose record uses that word. Search by place to see every ramp nearby.",)
    if material:
        rows = [r for r in rows if r["material"] in material]
    if args.council_owned:
        kept = [r for r in rows if r["ownership"] == "CCC"]
        extra["other_owners_hidden"] = len(rows) - len(kept)
        rows = kept
    if not args.include_out_of_service:
        kept = [r for r in rows if r["service_status"] == "In Service"]
        extra["out_of_service_hidden"] = len(rows) - len(kept)
        rows = kept
    if not rows:
        extra["no_match"] = "The register has no such ramp there. A private or new ramp may be missing"
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["site"], r["ramp_id"]))
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    what = "ramp of unrecorded material" if row["material"] in (None, "Unknown") else f"{row['material'].lower()} ramp"
    return f"{row['site']}: {what}, {row['service_status']}" + (", private" if row["ownership"] == "Private" else "")


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
