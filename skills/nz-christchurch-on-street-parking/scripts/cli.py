#!/usr/bin/env python3
"""Look up Christchurch street parking prices, time limits, hours and PayMyPark areas."""
from __future__ import annotations

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/MapServer/10",
    page="https://www.arcgis.com/home/item.html?id=cc277a6e57874d58962092d2c878bd27",
    publisher="Christchurch City Council", key="ParkingOnStreetCasualID",
    columns={"segment_id": ("ParkingOnStreetCasualID", "count"), "control": ("Control", "text"),
             "time_limit": ("TimeLimit", "text"), "hours": ("HoursOfRestriction", "text"),
             "hourly_rate_nzd": ("HourlyRate", "amount"), "paymypark_area": ("PayMyParkAreaCode", "text"),
             "spaces": ("ParkingSpaces", "count"), "clearway": ("Clearway", "text"),
             "service_status": ("ServiceStatus", "text"), "additional_information": ("AdditionalInformation", "text"),
             "last_edited": ("LastEditDate", "past_time")},
    required=("control",), changed="LastEditDate")
TERMS = ("control", "time_limit", "hours", "hourly_rate_nzd", "paymypark_area", "clearway", "service_status", "additional_information")
NOTES = ("Council records, not a view of the street. Follow the signs and the meter. A record edited long ago may be out of date.",
         "hourly_rate_nzd is New Zealand dollars an hour as published. Null means that no rate is recorded, not that parking is free. "
         "P60 is a 60 minute limit. Hours are New Zealand time.",
         "The source has no street names. Kerbs without a record here, and mobility, loading, bus, taxi and motorcycle parks, "
         "are not covered.")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--area", help="PayMyPark area code, such as C3")
    parser.add_argument("--control", choices=("metered", "time-restricted", "unrestricted"), help="kind of parking")
    parser.add_argument("--summary", action="store_true", help="group kerbs that share the same price, limit, hours and area")
    gis.add_place(parser, radius=200)
    gis.add_paging(parser)
    return parser


def handle(args) -> dict:
    gis.check_paging(args)
    if args.summary and args.format == "geojson":
        raise gis.InvalidInput("--summary has no map shapes. Use it without --format geojson")
    area = gis.where_from(args, max_radius=2000)
    if args.area:
        code = gis.choose(args.area, gis.distinct(LAYER.url, "PayMyParkAreaCode"), "PayMyPark area", exact_only=True)
        found = gis.read(LAYER, where=f"PayMyParkAreaCode IN ({', '.join(map(gis.quoted, code))})", area=area)
    else:
        found = gis.read(LAYER, area=area)
    rows = gis.nearest(found.rows)
    if args.control:
        rows = [r for r in rows if gis.fold(r["control"]) == args.control.replace("-", " ")]
    for row in rows:
        if row["control"] == "Metered" and row["hourly_rate_nzd"] is None:
            row["rate_note"] = "Metered, but the council's record has no rate"
    extra = {"currency": "NZD", "segments_matched": len(rows)}
    if args.summary:
        rows = grouped(rows)
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=NOTES, extra=extra)


def grouped(rows: list) -> list:
    groups: dict = {}
    for row in rows:
        group = groups.setdefault(tuple(row[t] for t in TERMS), {**{t: row[t] for t in TERMS}, "segments": 0, "spaces": 0})
        group["segments"] += 1
        group["spaces"] = None if group["spaces"] is None or row["spaces"] is None else group["spaces"] + row["spaces"]
        if row.get("rate_note"):
            group["rate_note"] = row["rate_note"]
        if "distance_m" in row:
            group["nearest_m"] = min(row["distance_m"], group.get("nearest_m", row["distance_m"]))
        edits = [d for d in (row["last_edited"], group.get("oldest_edit")) if d]
        group["oldest_edit"] = min(edits) if edits else None
    return sorted(groups.values(), key=lambda g: (g.get("nearest_m", 0), -g["segments"]))


def headline(row: dict) -> str:
    price = "no rate recorded" if row["hourly_rate_nzd"] is None else f"${row['hourly_rate_nzd']:.2f} an hour"
    place = f"PayMyPark {row['paymypark_area']}" if row["paymypark_area"] else "no PayMyPark area"
    count = f"{row['segments']} kerbs" if "segments" in row else f"kerb {row['segment_id']}"
    return f"{row['control']}, {price}, {row['time_limit']}, {row['hours'] or 'no hours recorded'}, {place}, {count}"


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
