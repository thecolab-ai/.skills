#!/usr/bin/env python3
"""Look up the published status of Christchurch City Council walking and mountain bike tracks."""
from __future__ import annotations

import re

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/HardSurface/FeatureServer/6",
    page="https://www.arcgis.com/home/item.html?id=866f1329087d46b4b4bd4b370aea297f",
    publisher="Christchurch City Council", key="WalkingMountainBikeRouteID",
    columns={"route_id": ("WalkingMountainBikeRouteID", "count"), "name": ("RouteName", "text"),
             "segment": ("RouteSegmentName", "text"), "activity": ("RouteTraffic", "text"),
             "published_status": ("RouteServiceStatus", "text"), "warning": ("RouteWarning", "text"),
             "comment": ("Comment", "text"), "area": ("RouteArea", "text"), "shared_use": ("RouteSharedUse", "text"),
             "dogs": ("RouteDogRestriction", "text"), "bike_grade": ("MountainBikeClassification", "text"),
             "difficulty": ("Difficulty", "text"), "wheelchair_accessible": ("WheelchairAccessible", "text"),
             "length": ("RouteDistance", "text"), "travel_time": ("RouteTravelTime", "text"), "track_type": ("TrackType", "text"),
             "land_owner": ("RouteLandOwnership", "text"), "description": ("Description", "text"),
             "council_page": ("InternetURL", "text"), "last_edited": ("LastEditDate", "past_time")},
    required=("published_status",), changed="LastEditDate")
NOTES = ("This is the council's record of each track, not a live view. A track shut today for rain, wind, fire risk or lambing can "
         "still say Open here. Check the council page and the signs at the track.",
         "Walking and mountain biking are separate records, and their status can differ on the same track.")
CLOSURE = re.compile(r"\bclos(?:ed|ure)\b|\bimpassable\b", re.I)


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--name", help='track name or part of one, such as "Okuti" or "Rapaki" (macrons optional)')
    parser.add_argument("--activity", choices=("walk", "mountain-bike"), help="only walking or only mountain bike records")
    parser.add_argument("--area", help='council area or part of one, such as "Port Hills" or "Banks Peninsula"')
    parser.add_argument("--not-open", action="store_true", help="only records whose status is not Open, or whose text mentions a closure")
    gis.add_place(parser, radius=1000)
    gis.add_paging(parser)
    return parser


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=10_000)
    found = gis.read(LAYER, area=area)
    rows, extra = found.rows, {}
    if args.area:
        areas = gis.choose(args.area, gis.distinct(LAYER.url, "RouteArea"), "area")
        extra["areas_matched"] = [a.strip() for a in areas]
    if args.name:
        wanted = gis.fold(args.name)
        if not wanted:
            raise gis.InvalidInput("--name needs letters or numbers")
        rows = [r for r in rows if any(wanted in gis.fold(r[k]) for k in ("name", "segment"))]
    if args.area:
        blank = [r for r in rows if r["area"] is None]
        rows = [r for r in rows if r["area"] in extra["areas_matched"]]
        if blank:
            extra["left_out_no_area"] = len(blank)
            found.warnings.append(f"{len(blank)} matching records name no area and were left out")
    if args.activity:
        blank = [r for r in rows if r["activity"] is None]
        rows = [r for r in rows if gis.fold(r["activity"]) == args.activity.replace("-", " ")]
        if blank:
            extra["left_out_no_activity"] = len(blank)
            found.warnings.append(f"{len(blank)} matching records do not say whether they are for walking or biking and were left out")
    for row in rows:
        if row["published_status"] == "Open":
            said = [k for k in ("warning", "comment", "description") if CLOSURE.search(row[k] or "")]
            if said:
                row["closure_mentioned"] = f"Status says Open, but the {' and '.join(said)} mentions a closure. It may be old or seasonal"
    if args.not_open:
        rows = [r for r in rows if r["published_status"] != "Open" or "closure_mentioned" in r]
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["published_status"] == "Open", gis.fold(r["name"] or "~"), r["route_id"]))
    if args.name and not rows:
        extra["no_match"] = "No council track record matched the name and filters here. That does not show whether the track is open"
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=NOTES, extra=extra)


def headline(row: dict) -> str:
    name = " / ".join(x for x in (row["name"], row["segment"]) if x) or f"Unnamed track {row['route_id']}"
    return f"{name} ({row['activity'] or 'activity not recorded'}): {row['published_status']}"


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
