#!/usr/bin/env python3
"""Find Christchurch City Council sports fields, courts and other sports areas."""
from __future__ import annotations

import sys
from collections import Counter

import gis

BASE = "https://gis.ccc.govt.nz/server/rest/services/OpenData/Recreation/FeatureServer"
SHARED = {"sport": ("SportCode", "text"), "level": ("SportLevel", "text"), "surface": ("SportSurface", "text"), "park": ("ParkName", "text"),
          "description": ("LongDescription", "text"), "season": ("SportSeason", "text"), "service_status": ("ServiceStatus", "text"),
          "last_edited": ("LastEditDate", "past_time")}
LAYERS = {
    "field": gis.Layer(url=f"{BASE}/3", page="https://www.arcgis.com/home/item.html?id=91034896240d428e82483440f9c21639",
                       publisher="Christchurch City Council", key="SportFieldID",
                       columns={"record_id": ("SportFieldID", "count"), "name": ("FieldName", "text"), "number": ("FieldNumber", "count"), **SHARED,
                                "season_start": ("SeasonStartDate", "day"), "season_end": ("SeasonEndDate", "day")},
                       required=("sport", "service_status"), changed="LastEditDate", changed_means="newest record edit in the layers read"),
    "court": gis.Layer(url=f"{BASE}/2", page="https://www.arcgis.com/home/item.html?id=98c45300885d48aaa46b1317921fa7b5",
                       publisher="Christchurch City Council", key="SportAreaID",
                       columns={"record_id": ("SportAreaID", "count"), "name": ("AreaName", "text"), "number": ("AreaNumber", "count"), **SHARED},
                       required=("sport", "service_status"), changed="LastEditDate", changed_means="newest record edit in the layers read"),
}
FIELDS = ("kind", "record_id", "name", "number", "sport", "level", "surface", "park", "description", "service_status", "season", "season_start",
          "season_end", "last_edited")
NOTES = ("This is the council's register, not today's ground status. It does not show closures for rain, bookings or games.",
         "One piece of grass can be several records, such as a winter rugby field and a summer cricket pitch, and one record can be several courts. "
         "season_start and season_end are the last dates recorded, mostly from 2022 to 2024.")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--sport", help='sport or part of its name, such as "Netball", "Touch" or "Skateboard". Soccer is Football')
    parser.add_argument("--park", help='park name or part of one, such as "Hagley" or "Burnside Park"')
    parser.add_argument("--surface", help='surface, such as "Grass", "Asphalt" or "Astroturf"')
    parser.add_argument("--kind", choices=("all", *LAYERS), default="all",
                        help="field: marked grass fields. court: courts, cricket wickets, skate and BMX areas, athletics areas (default all)")
    parser.add_argument("--include-out-of-service", action="store_true", help="also list fields and courts marked Out of Service")
    gis.add_place(parser, radius=1500)
    gis.add_paging(parser)
    return parser


def plain(text) -> str:
    """The source spells asphalt Ashphalt."""
    return gis.fold(text).replace("ashphalt", "asphalt")


def matching(wanted: str, layers: dict, column: str, what: str, contains: bool = False) -> list[str]:
    """Published values in either layer that a filter means. None is an error that lists them."""
    names = {name.strip() for layer in layers.values() for name in gis.distinct(layer.url, column)}
    words = plain(wanted)
    exact = [] if contains else [n for n in names if plain(n) == words]
    return sorted(exact or [n for n in names if words and words in plain(n)]) or gis.choose(wanted, names, what, exact_only=True)


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=10_000)
    layers = LAYERS if args.kind == "all" else {args.kind: LAYERS[args.kind]}
    extra, wanted, notes = {}, {}, NOTES
    for name, column in (("sport", "SportCode"), ("park", "ParkName"), ("surface", "SportSurface")):
        if getattr(args, name) is not None:
            wanted[name] = extra[f"{name}s_matched"] = matching(getattr(args, name), layers, column, name, contains=name == "park")

    rows, results, dates = [], {}, {}
    for kind, layer in layers.items():
        results[kind] = gis.read(layer, area=area)
        dates[kind] = gis.newest(layer)
        rows += [{**{k: r.get(k) for k in FIELDS}, "kind": kind, **{k: v for k, v in r.items() if k not in FIELDS}} for r in results[kind].rows]
    first = next(iter(results.values()))
    found = gis.Found(rows, first.url, len(rows), [f"{k} {i}" for k, f in results.items() for i in f.skipped],
                      [f"{kind}: {w}" for kind, f in results.items() for w in f.warnings], sum(f.repeated for f in results.values()))
    extra["layers"] = [{"kind": k, "dataset_page": layers[k].page, "source_url": f.url, "latest_data": dates[k]} for k, f in results.items()]

    for name in ("sport", "surface"):
        if name in wanted:
            unknown = sum(r[name] is None for r in rows)
            rows = [r for r in rows if r[name] in wanted[name]]
            if unknown:
                found.warnings.append(f"{unknown} records give no {name} and were left out")
    in_use = [r for r in rows if args.include_out_of_service or r["service_status"] == "In Service"]
    if "park" in wanted:
        blank = [f"{r['kind']} {r['record_id']}" for r in in_use if r["park"] is None]
        rows, in_use = ([r for r in some if r["park"] in wanted["park"]] for some in (rows, in_use))
        if blank:
            extra["left_out_no_park"] = blank
            notes += (f"{len(blank)} more records fit but name no park, so they are left out. Find them by place.",)
    if not args.include_out_of_service:
        extra["out_of_service_hidden"] = len(rows) - len(in_use)
    rows = in_use
    extra["by_sport"] = dict(Counter(r["sport"] for r in rows).most_common())
    if not rows:
        extra["no_match"] = "No records match these filters. Schools, clubs and indoor venues are mostly absent from this register."
        if extra.get("out_of_service_hidden"):
            extra["no_match"] += " Matching records marked Out of Service were hidden. Use --include-out-of-service to see them."
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["park"] or "~", r["sport"], r["name"] or "", r["record_id"]))
    main_layer = next(iter(layers.values()))
    return gis.answer(args, main_layer, found, rows, latest=max(filter(None, dates.values()), default=None), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    return f"{row['name'] or 'Unnamed'}, {row['park'] or 'park not recorded'} ({row['sport']}): {row['service_status']}"


def main(argv=None) -> int:
    words = sys.argv[1:] if argv is None else argv
    court = "--kind=court" in words or ("--kind" in words and words[words.index("--kind") + 1:][:1] == ["court"])
    return gis.run(argv, LAYERS["court" if court else "field"], build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
