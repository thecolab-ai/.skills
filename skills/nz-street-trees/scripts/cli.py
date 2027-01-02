#!/usr/bin/env python3
"""List the trees that Christchurch and Wellington city councils have recorded on a street, in a park or near a place."""
from __future__ import annotations

import re
import sys
from collections import Counter

import gis

COUNCILS = {
    "christchurch": gis.Layer(
        url="https://gis.ccc.govt.nz/server/rest/services/OpenData/Tree/FeatureServer/0",
        page="https://www.arcgis.com/home/item.html?id=0c557c04453e435ba1e50389db0ede90",
        publisher="Christchurch City Council", key="TreeID",
        columns={"tree_id": ("TreeID", "count"), "species": ("Species", "text"), "common_name": ("CommonName", "text"),
                 "site": ("SiteName", "text"), "record_status": ("ServiceStatus", "text"), "age_class": ("AgeClass", "text"),
                 "height_m": ("Height", "amount"), "crown_spread_m": ("CrownSpread", "amount"), "owner": ("Ownership", "text"),
                 "protection": ("Protection", "text"), "planted": ("PlantedDate", "past_day"),
                 "last_observed": ("ObservationDate", "past_day"), "last_edited": ("LastEditDate", "past_time")},
        required=("species", "record_status"), changed="LastEditDate", stale_days=120),
    "wellington": gis.Layer(
        url="https://gis.wcc.govt.nz/arcgis/rest/services/Parks/Parks/MapServer/53",
        page="https://data-wcc.opendata.arcgis.com/",
        publisher="Wellington City Council", key="OBJECTID",
        columns={"tree_id": ("OBJECTID", "count"), "species": ("botanical_name", "text"), "other": ("botanical_name_other", "text"),
                 "site": ("address_thoroughfare", "text"), "suburb": ("address_locality", "text"), "age_class": ("age", "text"),
                 "height_m": ("height", "amount"), "condition": ("vitality", "text"), "owner": ("owner", "text"),
                 "last_observed": ("last_visited", "past_day")},
        changed="last_visited", changed_means="newest recorded tree visit in the layer", stale_days=365),
}
WELLINGTON = (174.60, -41.38, 174.92, -41.13)
WCC_ADDRESSES = "https://gis.wcc.govt.nz/arcgis/rest/services/PropertyAndBoundaries/Address/MapServer/0"
GONE = ("Removed", "Stump")
FIELDS = ("tree_id", "species", "common_name", "site", "suburb", "record_status", "age_class", "condition", "height_m", "crown_spread_m",
          "owner", "protection", "planted", "last_observed", "last_edited")
MOST_NAMES = 60  # species in one question, to keep addresses short
NOTES = {"christchurch": ("This is the council's own tree register. Most trees on private land are not in it.",
                          "Sizes and age classes date from last_observed, which can be many years ago."),
         "wellington": ("This is the council's own tree list. Most trees on private land and in the bush reserves are not in it.",
                        "Most records have no visit date, and Wellington gives scientific names only. Trees may have changed or gone since.")}


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--council", required=True, choices=tuple(COUNCILS))
    parser.add_argument("--street", help='street, or in Christchurch also a park, in full: "Whitburn Avenue", "Hagley Park South"')
    parser.add_argument("--species", help='species words, such as "ginkgo", "Metrosideros excelsa" or, in Christchurch only, "pin oak"')
    parser.add_argument("--include-removed", action="store_true", help="also list Christchurch trees recorded as removed or a stump")
    gis.add_place(parser, radius=50)
    gis.add_paging(parser)
    return parser


def species_named(wanted: str, council: str) -> dict[str, list]:
    """Published species that hold the words, by source column. Whole words win over parts of words."""
    layer, words = COUNCILS[council], gis.fold(wanted)
    if len(words) < 3:
        raise gis.InvalidInput("--species needs at least three letters")
    columns = [layer.columns[k][0] for k in ("species", "other") if k in layer.columns]
    names = {column: gis.distinct(layer.url, column) for column in columns}
    for test in (lambda n: f" {words} " in f" {gis.fold(n)} ", lambda n: words in gis.fold(n)):
        found = {column: [n for n in names[column] if test(n)] for column in columns}
        if any(found.values()):
            return found
    raise gis.InvalidInput(f"{publisher(council)} has no recorded species with {wanted!r} in its name."
                           + (" Wellington uses scientific names only, such as Metrosideros excelsa for pōhutukawa" if council == "wellington"
                              else " Check the spelling, or try the scientific name"))


def publisher(council: str) -> str:
    return COUNCILS[council].publisher


def wellington_addresses(where: str, columns: str, **options) -> list[dict]:
    data, _ = gis.call(WCC_ADDRESSES, {"where": where, "outFields": columns, "returnGeometry": "false", **options})
    return gis.features_of(data, set(columns.split(",")))


def wellington_address(text: str) -> tuple[float, float, str]:
    """A Wellington street address as coordinates, from the LINZ addresses that the council publishes."""
    street, _, rest = text.partition(",")
    match = re.fullmatch(r"(?:(?:flat|unit)\s+)?(?:(\w+)\s*/\s*)?(\d+)\s*([a-z]?)\s+(\D*[^\W\d]\D*)", street.strip(), re.I)
    if not match:
        raise gis.InvalidInput('write --address as a number and street, such as "11 Parsons Glen, Karori"')
    wanted, suburb = gis.road_words(match[4]), gis.fold(re.sub(r"\d+", "", rest.partition(",")[0]))
    unit = rf"{match[1]}\s*/\s*" if match[1] else ""
    number = re.compile(rf"^{unit}{int(match[2])}\s*{match[3]}\s+", re.I)
    hits = {}
    for record in wellington_addresses(f"address_number={int(match[2])} AND UPPER(road_name) LIKE {gis.like(wanted)}",
                                       "full_road_name,suburb_locality,full_address", returnGeometry="true", outSR=4326):
        a, point = record["attributes"], record.get("geometry") or {}
        if not number.match(a["full_address"]):
            continue
        if gis.road_words(a["full_road_name"]) == wanted and suburb in ("", "wellington", gis.fold(a["suburb_locality"])) and "x" in point:
            hits.setdefault(a["suburb_locality"], []).append((len(a["full_address"]), a["full_address"], point["y"], point["x"]))
    if not hits:
        raise gis.InvalidInput(f"{text!r} is not in Wellington City Council's address list. Check the number, street and suburb")
    if len(hits) > 1:
        raise gis.InvalidInput(f"{text!r} matches several places: {'; '.join(sorted(min(v)[1] for v in hits.values()))}. Add the suburb after a comma")
    _, name, lat, lon = min(next(iter(hits.values())))
    return round(lat, 6), round(lon, 6), name


def is_street(name: str, council: str) -> bool:
    """Whether the council's address list has a street of this name."""
    if council == "wellington":
        records = wellington_addresses(f"UPPER(road_name) LIKE {gis.like(name)}", "full_road_name", returnDistinctValues="true")
        return any(gis.road_words(r["attributes"]["full_road_name"]) == name for r in records)
    data, _ = gis.call(gis.ADDRESSES, {"where": f"UPPER(RoadName) LIKE {gis.like(name)}", "returnDistinctValues": "true",
                                       "outFields": "RoadNamePrefix,RoadName,RoadNameSuffix", "returnGeometry": "false"})
    return any(gis.road_words(" ".join(str(r["attributes"].get(k) or "") for k in ("RoadNamePrefix", "RoadName", "RoadNameSuffix"))) == name
               for r in gis.features_of(data, {"RoadName"}))


def sites_named(text: str, council: str) -> tuple[list, list]:
    """Published site names that mean this street or park, and others that share a word with it."""
    name, layer = gis.road_words(text), COUNCILS[council]
    if not name or name[0].isdigit() or "," in text:
        raise gis.InvalidInput('--street takes a street or park name alone, such as "Whitburn Avenue". Use --address for one property')
    column, main = layer.columns["site"][0], set(name.split()) - gis.PLAIN_WORDS
    data, _ = gis.call(layer.url, {"where": f"UPPER({column}) LIKE {gis.like(name)}", "outFields": column, "returnDistinctValues": "true",
                                   "returnGeometry": "false"})
    names = [r["attributes"][column] for r in gis.features_of(data, {column})]
    sites = [n for n in names if gis.road_words(n) == name]
    near = sorted({n.strip() for n in names if main & set(gis.fold(n).split())})
    if not sites and not is_street(name, council):
        raise gis.InvalidInput(f"{text!r} is not a street in {publisher(council)}'s address list or a site in its tree list."
                               + (f" Sites with that word: {'; '.join(near[:12])}" if near else " Check the spelling"))
    return sites, near


def tidy(row: dict) -> dict:
    """The same fields for both councils. What one of them does not publish is null."""
    row["species"] = row["species"] or row.get("other")
    return {**{k: row.get(k) for k in FIELDS}, **{k: v for k, v in row.items() if k not in FIELDS and k != "other"}}


def handle(args) -> dict:
    offset = gis.check_paging(args)
    layer, notes, extra = COUNCILS[args.council], NOTES[args.council], {"council": args.council}
    located = None
    if args.council == "wellington" and args.address and args.lat is None and args.bbox is None:
        args.lat, args.lon, located = wellington_address(args.address)
        args.address = None
    area = gis.where_from(args, WELLINGTON if args.council == "wellington" else gis.CHRISTCHURCH, max_radius=1000)
    if located:
        area.about["matched_address"] = located
    if args.street is None and args.species is None and not area:
        raise gis.InvalidInput("give a --street, a --species or a place")
    named = species_named(args.species, args.council) if args.species is not None else None
    if named:
        extra["species_matched"] = sorted({n.strip() for names in named.values() for n in names})
    hide = args.council == "christchurch" and not args.include_removed

    kind = ""
    if named and len(extra["species_matched"]) <= MOST_NAMES:
        kind = "(" + " OR ".join(f"{column} IN ({','.join(map(gis.quoted, names))})" for column, names in named.items() if names) + ")"
    if args.street is None and not area:  # a whole city's trees of one kind, paged at the source
        if not kind:
            raise gis.InvalidInput(f"{len(extra['species_matched'])} species match {args.species!r}. Use a longer name, or add a street or place")
        where = kind + (f" AND ServiceStatus NOT IN ({','.join(map(gis.quoted, GONE))})" if hide else "")
        found = gis.read_page(layer, where=where, order=layer.columns["site"][0], limit=args.limit, offset=offset)
        return gis.answer(args, layer, found, [tidy(r) for r in found.rows], total=found.total, latest=gis.newest(layer), notes=notes, extra=extra)

    where = kind or "1=1"
    if args.street is not None:
        sites, near = sites_named(args.street, args.council)
        where = f"{layer.columns['site'][0]} IN ({','.join(map(gis.quoted, sites))})" if sites else "1=0"
        where += f" AND {kind}" if kind else ""
        extra["other_sites_with_that_word"] = [n for n in near if n not in {s.strip() for s in sites}][:12]
    found = gis.read(layer, where=where, area=area)
    rows = [tidy(r) for r in found.rows]
    if hide:
        kept = [r for r in rows if r["record_status"] not in GONE]
        extra["removed_or_stump_hidden"] = len(rows) - len(kept)
        rows = kept
    if named:
        wanted = set(extra["species_matched"])
        rows = [r for r in rows if r["species"] in wanted]
    extra["by_species"] = [{"species": name, "trees": n} for name, n in Counter(r["species"] or "not recorded" for r in rows).most_common()]
    extra["species_count"] = len({r["species"] for r in rows} - {None})
    if not rows:
        extra["no_match"] = "The council's list has no such tree there. It does not hold every tree in the city"
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["species"] or "~", r["tree_id"]))
    return gis.answer(args, layer, found, rows, latest=gis.newest(layer), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    return f"{row['species'] or 'Species not recorded'}, {row['site'] or 'no street recorded'}" + (
        f" ({row['record_status']})" if row["record_status"] in GONE else "")


def main(argv=None) -> int:
    words = sys.argv[1:] if argv is None else argv
    council = "wellington" if any(w in ("wellington", "--council=wellington") for w in words) else "christchurch"
    return gis.run(argv, COUNCILS[council], build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
