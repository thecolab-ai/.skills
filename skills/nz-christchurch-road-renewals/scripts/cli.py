#!/usr/bin/env python3
"""Look up Christchurch streets and footpaths in the council's road renewal programme."""
from __future__ import annotations

import re

import gis

LAYER = gis.Layer(
    url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/FeatureServer/3",
    page="https://www.arcgis.com/home/item.html?id=c3847d641c39460486256cbcbcae3f92",
    publisher="Christchurch City Council", key="RAMMRoadAssetsFWPID",
    columns={"record_id": ("RAMMRoadAssetsFWPID", "count"), "programme_id": ("system_id", "count"), "road": ("road_id", "text"),
             "start_m": ("start_m", "amount"), "end_m": ("end_m", "amount"), "asset": ("asset_type", "text"),
             "financial_year": ("financial_year", "text"), "planning_status": ("planning_status", "text"),
             "treatment": ("treat_funct", "text"), "proposed_material": ("proposed_material", "text"),
             "last_edited": ("LastEditDate", "past_time")},
    required=("road", "financial_year", "planning_status"), changed="LastEditDate", stale_days=120)
NOTES = ("This is a programme, not a timetable. It gives a financial year (1 July to 30 June), never a work date, and years can change.",
         "start_m and end_m are metres along the council's road line, not house numbers.")
ASSETS = {"road": "Carriageway", "footpath": "Pathway", "channel": "Channel", "whole-width": "Entire Road Width"}
SUFFIXES = {**gis.SUFFIXES, "drv": "drive", "crt": "court", "blvd": "boulevard", "jct": "junction"}
HALVES = {"north", "south", "east", "west"}


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--road", help='road name without a number or suburb, such as "Dyers Pass Road" or "Colombo St"')
    parser.add_argument("--year", help='financial year, such as "2026/27"')
    parser.add_argument("--planning-status", help='published status or part of one, such as "Ready To Deliver" or "Completed"')
    parser.add_argument("--asset", choices=tuple(ASSETS), help="road surface, footpath, kerb and channel, or the whole road width")
    gis.add_place(parser, radius=40)
    gis.add_paging(parser)
    return parser


def words_of(name: str) -> list[str]:
    """A road name as comparable words: DYERS PASS RD 1 and Dyers Pass Road both start dyers pass road."""
    words = gis.fold(re.sub(r"([A-Za-z])(\d)", r"\1 \2", name)).split()
    return [{"saint": "st", "mount": "mt"}.get(w, w) for w in words[:1]] + [SUFFIXES.get(w, w) for w in words[1:]]


def is_road(words: list[str]) -> bool:
    """Whether the council's address list has a road of this name."""
    data, _ = gis.call(gis.ADDRESSES, {"where": f"UPPER(RoadName) LIKE {gis.like(' '.join(words))}", "returnDistinctValues": "true",
                                       "outFields": "RoadNamePrefix,RoadName,RoadNameSuffix", "returnGeometry": "false"})
    names = [" ".join(str(r["attributes"].get(k) or "") for k in ("RoadNamePrefix", "RoadName", "RoadNameSuffix"))
             for r in gis.features_of(data, {"RoadName"})]
    return any(words_of(n)[:len(words)] == words for n in names)


def handle(args) -> dict:
    gis.check_paging(args)
    area = gis.where_from(args, max_radius=2000)
    asked, extra, words, notes = [], {}, [], NOTES
    if args.road is not None:
        words = words_of(args.road)
        if not words or "," in args.road or words[0].isdigit():
            raise gis.InvalidInput('--road takes a road name alone, such as "Colombo Street". Use --address for one property')
        asked.append(f"UPPER(road_id) LIKE {gis.like(' '.join(words))}")
    for name, column in (("year", "financial_year"), ("planning_status", "planning_status")):
        wanted = getattr(args, name)
        if wanted is not None:
            chosen = gis.choose(wanted, gis.distinct(LAYER.url, column), name.replace("_", " "), exact_only=name == "year")
            asked.append(f"{column} IN ({','.join(map(gis.quoted, chosen))})")
            extra[f"{name}_matched"] = chosen
    if args.asset:
        asked.append(f"asset_type = {gis.quoted(ASSETS[args.asset])}")
    if not asked and not area:
        raise gis.InvalidInput("give a --road, a place, a --year, a --planning-status or an --asset")
    found = gis.read(LAYER, where=" AND ".join(asked) or "1=1", area=area)
    rows, seen = [], set()
    for row in found.rows:  # the source repeats a few records word for word
        same = tuple(v for k, v in row.items() if k not in ("record_id", "_shape", "source_errors"))
        if same not in seen:
            seen.add(same)
            rows.append(row)
    if len(rows) < len(found.rows):
        extra["identical_records_merged"] = len(found.rows) - len(rows)
    if words:
        full = words
        named = {r["road"]: words_of(r["road"]) for r in rows}
        if words[-1] in HALVES and len(words) > 2 and not any(n[:len(words)] == words for n in named.values()):
            words = words[:-1]  # the programme numbers the halves of Durham Street, and does not call them north or south
            notes += (f"The programme has no {args.road!r} by that name, so this is every section of the road without the last word.",)
        others = sorted(road for road, name in named.items() if name[:len(words)] != words)
        rows = [r for r in rows if r["road"] not in others]
        others = [road for road in others if (set(words) - gis.PLAIN_WORDS) & set(named[road])]
        if not rows:
            known = is_road(full)
            if not known and (len(asked) > 1 or area):
                # Some programme names (including walkways) have no street addresses.
                unfiltered = gis.read(LAYER, where=asked[0], shapes=False)
                known = any(words_of(r["road"])[:len(words)] == words for r in unfiltered.rows)
            if not known:
                raise gis.InvalidInput(f"no road called {args.road!r} in the programme or in the council's address list. Check the spelling."
                                       + (f" Similar names in the programme: {'; '.join(others[:8])}" if others else ""))
            if others:
                extra["other_roads_with_that_word"] = others[:20]
    if not rows:
        extra["no_match"] = "No matching section is in the programme now. That does not mean that no work is planned"
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["financial_year"], r["road"], r["asset"] or "", r["start_m"] or 0, r["record_id"]))
    return gis.answer(args, LAYER, found, rows, latest=gis.newest(LAYER), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    return (f"{row['road']}, {row['asset'] or 'asset not recorded'}, metres {row['start_m']} to {row['end_m']}: "
            f"{row['financial_year']}, {row['planning_status']}")


def main(argv=None) -> int:
    return gis.run(argv, LAYER, build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
