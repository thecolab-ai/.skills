#!/usr/bin/env python3
"""Find cycle stands and repair stations that Christchurch City Council has recorded."""
from __future__ import annotations

import re
from collections import Counter

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Cycle/FeatureServer/0",
    page="https://www.arcgis.com/home/item.html?id=146e63d5509142d2aff5e8a3c643aa2a",
    publisher="Christchurch City Council", key="CycleEquipmentID",
    columns={"stand_id": ("CycleEquipmentID", "count"), "type": ("Type", "text"), "design": ("CycleStandDesign", "text"),
             "bikes": ("NumberOfBikes", "count"), "number_of_stands": ("NumberOfAssets", "count"), "service_status": ("ServiceStatus", "text"),
             "owner": ("Ownership", "text"), "site": ("SiteName", "text"), "position": ("AssetLongDescription", "text"),
             "surveyed": ("SurveyDate", "past_day"), "last_edited": ("LastEditDate", "past_time")},
    required=("type", "service_status"), changed="LastEditDate")
NOTES = ("bikes is the number of bikes the stand is recorded as holding. It says nothing about free spaces now.",
         "Each stand was checked on its surveyed date, often years ago. A stand marked Private belongs to a business or another owner.")
TYPES = {"stand": "Cycle Stand", "repair-station": "Cycle Repair Station", "all": None}


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--type", choices=tuple(TYPES), default="stand", help="stand (default), repair-station, or all with barriers and unlabelled items")
    parser.add_argument("--site", help='council park or facility, such as "Jellie Park" or "Hagley"')
    parser.add_argument("--design", help='stand design or part of one, such as "Locky Dock" or "Sheffield"')
    parser.add_argument("--include-out-of-service", action="store_true", help="also list stands marked out of service or removed")
    gis.add_place(parser, radius=300)
    gis.add_paging(parser)
    return parser


def plain(site: str | None) -> str | None:
    """The name in "PRK_0623 - English Park", without the register code."""
    return re.sub(r"^[A-Z]+_\d+\s*-\s*", "", site or "").strip() or None


def sites_like(wanted: str) -> list[str]:
    """Every published site with the words in its name. A park and the pool in it are separate sites."""
    sites, words = sorted({plain(s) for s in gis.distinct(LAYER.url, "SiteName")} - {None}), gis.fold(wanted)
    chosen = [s for s in sites if words and words in gis.fold(s)]
    if not chosen:
        raise gis.InvalidInput(f"no recorded item names a site like {wanted!r}. Most name no site, so try --address. Sites: {'; '.join(sites)}")
    return chosen


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args)
    extra, notes = {}, NOTES
    designs = gis.choose(args.design, gis.distinct(LAYER.url, "CycleStandDesign"), "design") if args.design is not None else None
    found = gis.read(LAYER, area=area)
    rows = found.rows
    for row in rows:  # "PRK_0623 - English Park" is a register code and a name
        row["site"] = plain(row["site"])
    if args.site is not None:
        extra["sites_matched"] = sites_like(args.site)
        rows = [r for r in rows if r["site"] in extra["sites_matched"]]
        notes += ("Two in three records name no site, so a stand in this place can be missing here. Search with --address or --lat and --lon too.",)
    if designs:
        extra["designs_matched"] = [d.strip() for d in designs]
        rows = [r for r in rows if r["design"] in extra["designs_matched"]]
    if not args.include_out_of_service:
        extra["out_of_service_hidden"] = sum(r["service_status"] != "In Service" for r in rows)
        rows = [r for r in rows if r["service_status"] == "In Service"]
    if TYPES[args.type]:
        extra["other_items_here"] = dict(Counter(r["type"] for r in rows if r["type"] != TYPES[args.type]))
        rows = [r for r in rows if r["type"] == TYPES[args.type]]
    if not rows:
        extra["no_match"] = "The council's list has none there. Shops, workplaces and other owners may have stands that it does not record"
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["site"] or "~", r["stand_id"]))
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    holds = f"holds {row['bikes']} bikes" if row["bikes"] is not None else "number of bikes not recorded"
    return f"{row['type']}, {row['site'] or 'no site name'}: {holds if row['type'] == 'Cycle Stand' else row['service_status']}"


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
