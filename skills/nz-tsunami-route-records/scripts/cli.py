#!/usr/bin/env python3
"""List the tsunami evacuation routes that Christchurch and Gisborne councils have recorded on their maps."""
from __future__ import annotations

import sys
from urllib.parse import urlsplit

import gis

COUNCILS = {
    "christchurch": gis.Layer(
        url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/4",
        page="https://www.arcgis.com/home/item.html?id=495a196120b548938cd3b11ba940a33d",
        publisher="Christchurch City Council", key="TsunamiEvacuationRouteID",
        columns={"record_id": ("TsunamiEvacuationRouteID", "count"), "area": ("RouteName", "text"), "roads": ("RouteDescription", "text"),
                 "last_edited": ("LastEditDate", "past_time")},
        required=("area", "roads"), changed="LastEditDate", stale_days=730),
    "gisborne": gis.Layer(
        url="https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/Tsunami_Evacuation_Route/FeatureServer/0",
        page="https://www.arcgis.com/home/item.html?id=8ee08e54d25b4a11a438a2f5fea87754",
        publisher="Gisborne District Council", key="FID",
        columns={"record_id": ("FID", "count"), "roads": ("name", "text"), "route_type": ("Type", "text")},
        required=("route_type",), changed_means="last data edit of the whole layer, as the map service gives it", stale_days=730),
}
GISBORNE = (177.10, -39.00, 178.65, -37.45)
FIELDS = ("record_id", "area", "roads", "route_type", "last_edited")
TYPES = {"vehicle": "Vehicle Route", "foot": "Foot Route", "alternate": "Alternate Route"}
NOTES = ("These are map records, not directions or a warning. They do not show whether a road is open or safe now, or which way to go. "
         "In an emergency follow Civil Defence: https://www.civildefence.govt.nz/",
         "One route can be several lines, so the number of records is not the number of routes.")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--council", required=True, choices=tuple(COUNCILS))
    parser.add_argument("--name", help='road, or in Christchurch also an area, such as "Awapuni Road" or "Sumner"')
    parser.add_argument("--type", choices=tuple(TYPES), help="Gisborne only: vehicle, foot or alternate route")
    gis.add_place(parser, radius=500)
    gis.add_paging(parser)
    return parser


def words(text: str | None) -> str:
    """Words to compare, with Rd and Road the same: " bridge street " finds "Marine Parade - Bridge St"."""
    plain = gis.fold(text).split()
    return " ".join(["", *plain[:1], *(gis.SUFFIXES.get(w, w) for w in plain[1:]), ""])


def layer_date(layer: gis.Layer) -> str | None:
    """When the data of a layer without dated records was last edited."""
    try:
        about = gis.nzfetch.fetch_json(f"{layer.url}?f=json", allowed_hosts={urlsplit(layer.url).hostname}, timeout=gis.TIMEOUT, same_page=True)
        return gis.value(about["editingInfo"]["dataLastEditDate"], "past_time")
    except (gis.nzfetch.FetchError, KeyError, TypeError, ValueError):  # the routes still stand, with their age unknown
        return None


def handle(args) -> dict:
    gis.check_paging(args)
    layer, notes, extra = COUNCILS[args.council], NOTES, {"council": args.council}
    if args.council == "gisborne" and args.address is not None:
        raise gis.InvalidInput("--address works for Christchurch only. For Gisborne give --lat and --lon")
    if args.council == "christchurch" and args.type:
        raise gis.InvalidInput("Christchurch does not publish a route type, so --type works for Gisborne only")
    area = gis.where_from(args, GISBORNE if args.council == "gisborne" else gis.CHRISTCHURCH)
    found = gis.read(layer, area=area)
    rows = [{**{k: r.get(k) for k in FIELDS}, **{k: v for k, v in r.items() if k not in FIELDS}} for r in found.rows]
    if args.type:
        rows = [r for r in rows if r["route_type"] == TYPES[args.type]]
    if args.name is not None:
        wanted = words(args.name)
        if not wanted.strip():
            raise gis.InvalidInput("--name needs letters")
        unnamed = sum(r["roads"] is None for r in rows)
        rows = [r for r in rows if wanted in words(r["area"]) or wanted in words(r["roads"])]
        if unnamed:
            extra["unnamed_lines"] = unnamed
            notes += (f"{unnamed} recorded lines have no road name, so this name search cannot find them. Search by --lat and --lon as well.",)
        if not rows:
            extra["no_match"] = "No named route record matches these filters. That does not show that the road is off every route, or that it is safe"
    elif not rows:
        extra["no_match"] = "No route record matches these filters. That does not show that the place is safe or outside a tsunami zone"
    latest = gis.newest(layer) if layer.changed else layer_date(layer)
    if latest and not layer.changed:
        notes += ("The date is the last edit of the whole layer. It does not show when any individual route was checked.",)
    if latest is None and not layer.changed:
        notes += ("The council's map service did not say when these records were last edited, so their age is unknown.",)
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["area"] or "", r["roads"] or "~", r["record_id"]))
    return gis.answer(args, layer, found, rows, latest=latest, area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    return " | ".join(x for x in (row["area"], row["roads"] or "No road name recorded", row["route_type"]) if x)


def main(argv=None) -> int:
    given = sys.argv[1:] if argv is None else argv
    council = "gisborne" if any(w in ("gisborne", "--council=gisborne") for w in given) else "christchurch"
    return gis.run(argv, COUNCILS[council], build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
