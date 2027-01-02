#!/usr/bin/env python3
"""What Auckland's parks have: barbecues, toilets, playgrounds and other amenities."""
from __future__ import annotations

import json
import re

import arcgis
from arcgis import Answer, ArgumentParser, InputError, SourceError

BASE = "https://services1.arcgis.com/n4yPwebTjJCmXB6W/ArcGIS/rest/services"
FURNITURE = BASE + "/Park_Fixture_Furniture/FeatureServer/0"
BUILDINGS = BASE + "/Park_Asset_Location/FeatureServer/0"
ITEMS = {FURNITURE: "6791310ce58c45649be085c94bd6364f", BUILDINGS: "32650b8d6d0f4483933290faa35cddcd"}
TITLES = {FURNITURE: "Park furniture", BUILDINGS: "Park buildings and playgrounds"}
PUBLISHER = "Auckland Council"
LICENCE = "CC BY 4.0, Auckland Council. No copying of a substantial amount without its written consent"
COMMON = {"OBJECTID": "OID", "AssetGroup": "String", "VALIDATIONSTATE": "SmallInteger", "DESCRIPTION": "String",
          "SITE": "String", "SITEDESCRIPTION": "String", "LOCALBOARD": "String", "STREETNUMBER": "String",
          "STREETNAME": "String", "CITY": "String"}
FIELDS = {FURNITURE: COMMON, BUILDINGS: {**COMMON, "AssetType": "String"}}
# The council's labels for each amenity, by list.
LABELS = {
    "bbq": {FURNITURE: ("BBQ",)},
    "table": {FURNITURE: ("Table",)},
    "drinking-fountain": {FURNITURE: ("Drinking Fountain",)},
    "shower": {FURNITURE: ("Shower", "Beach Shower")},
    "bike-stand": {FURNITURE: ("Bike Stand",)},
    "rubbish-bin": {FURNITURE: ("Rubbish Bin",)},
    "fitness": {FURNITURE: ("Fitness Station",), BUILDINGS: ("Fitness Station - Public Access", "Fitness -  Public Access")},
    "dog-agility": {FURNITURE: ("Fitness Station",), BUILDINGS: ("Dog Agility Course",)},
    "toilet": {BUILDINGS: ("Public Toilet", "Toilet/Changing")},
    "changing-room": {BUILDINGS: ("Changing Shed", "Toilet/Changing")},
    "playground": {BUILDINGS: ("Playground - Public Access",)},
    "court": {BUILDINGS: ("Playspace - Public Access", "Half Court - Public Access", "Half Courts - Public Access")},
    "pump-track": {BUILDINGS: ("Pump Track", "Bump Track")},
}
BOARDS = ("Albert-Eden", "Aotea/Great Barrier", "Devonport-Takapuna", "Franklin", "Henderson-Massey",
          "Hibiscus and Bays", "Howick", "Kaipatiki", "Mangere-Otahuhu", "Manurewa", "Maungakiekie-Tamaki", "Orakei",
          "Otara-Papatoetoe", "Papakura", "Puketapapa", "Rodney", "Upper Harbour", "Waiheke", "Waitakere Ranges",
          "Waitemata", "Whau")
MOST = 4000
DOGS = "^dogs|dog.?agility"
LIMIT = "An asset list, not live: it does not show whether anything is open, working or clean today."
SAME = "Amenities are matched by the council's park number. One next door under another number is missed."


def tidy(value) -> str | None:
    """Published text, with UTF-8 that was once read as Windows-1252 put right."""
    found = arcgis.text(value)
    if not found or found.isascii():
        return found
    try:
        raw = b"".join(char.encode("latin-1") if ord(char) < 256 else char.encode("cp1252") for char in found)
        return raw.decode("utf-8")
    except UnicodeError:
        return found


def amenities_of(label: str | None, description: str) -> tuple:
    """The amenity names for one record. Nothing at all for a kind this skill does not name."""
    said = description.lower()
    if label is None or label == "Playspace - Public Access" or label.startswith("Playground"):
        for words, amenity in (("playground", "playground"), ("court|basketball", "court"),
                               (DOGS, "dog-agility"), ("fitness", "fitness")):
            if re.search(words, said):
                return (amenity,)
        return ("playground",) if (label or "").startswith("Playground") else ()
    if label == "Fitness Station":
        return ("dog-agility",) if re.search(DOGS, said) else ("fitness",)
    return tuple(name for name, lists in LABELS.items() if any(label in labels for labels in lists.values()))


def parse_item(feature) -> dict:
    row = feature["attributes"]
    if row["VALIDATIONSTATE"] != 3:
        raise ValueError("not marked valid and public")
    label = arcgis.text(row["AssetType"] if "AssetType" in row else row["AssetGroup"])
    description = tidy(row["DESCRIPTION"]) or ""
    place = arcgis.lon_lat(feature)
    if place is None:
        raise ValueError("no position")
    access = next((word for word in ("public", "exclusive") if f"{word} access" in (label or "").lower()), None)
    return {"amenities": list(amenities_of(label, description)), "label": label or arcgis.text(row["AssetGroup"]),
            "description": description or None, "access": access,
            "marked_closed": bool(re.match(r"clsd|closed", description, re.I)), "lat": place[1], "lon": place[0]}


def parse(feature) -> dict:
    row = feature["attributes"]
    item = parse_item(feature)
    site = arcgis.text(row["SITE"])
    if site is None:
        # A few real amenities belong to no park in the list. They cannot be joined, but are not a changed source.
        return {"site": None, "record": row["OBJECTID"], "item": item}
    if not site.isdigit():
        raise ValueError("no park number")
    street = " ".join(value for value in (tidy(row["STREETNUMBER"]), tidy(row["STREETNAME"])) if value)
    return {"site": site, "name": arcgis.required(tidy(row["SITEDESCRIPTION"])), "local_board": arcgis.text(row["LOCALBOARD"]),
            "address": ", ".join(value for value in (street, tidy(row["CITY"])) if value) or None,
            "item": item}


def usable(item: dict, amenity: str) -> bool:
    """In service as far as the list says, and open to the public where the list says who may use it."""
    if amenity not in item["amenities"] or item["marked_closed"] or item["access"] == "exclusive":
        return False
    return amenity != "playground" or item["access"] == "public"


def named(wanted) -> str:
    """Names that may match, plus every garbled one. ``has_words`` decides once they are repaired."""
    return (f"({arcgis.like('SITEDESCRIPTION', wanted)}) OR SITEDESCRIPTION LIKE '%\u00c4%' "
            "OR SITEDESCRIPTION LIKE '%\u00c5%'")


def source(url, layer=None, failure=None) -> dict:
    return {"title": TITLES[url], "publisher": PUBLISHER, "source_url": url, "checked": failure is None,
            "latest_data": layer.edited.isoformat(timespec="seconds") if layer else None,
            **({"error": str(failure)[:200]} if failure else {})}


def scope(args):
    """The where clauses, spatial arguments and name check for the area asked about."""
    where, spatial, wanted = [], {}, arcgis.words(args.name, "--name")
    if args.board:
        where.append(f"LOCALBOARD = {arcgis.quoted(arcgis.pick(args.board, BOARDS, 'local board'))}")
    if wanted:
        where.append(named(wanted))
    if (args.lat is None) != (args.lon is None):
        raise InputError("--lat and --lon go together")
    if args.lat is not None:
        spatial = arcgis.near(args.lat, args.lon, args.within or 1000)
    elif args.within:
        raise InputError("--within needs --lat and --lon")
    if not where and not spatial:
        raise InputError("say where to look: --board, --name, or --lat with --lon")
    return where, spatial, wanted


def gather(url, where, spatial, wanted):
    """The items in one list that match, as (layer, records, skipped, rows)."""
    layer = arcgis.open_layer(url, ITEMS[url], FIELDS[url])
    clause = " AND ".join(f"({part})" for part in where) or "1=1"
    if wanted and arcgis.count(url, clause, **spatial) > MOST:
        raise InputError("that name fits too many records. Add another word or a --board")
    rows = arcgis.read(url, FIELDS[url], where=clause, positions=True, **spatial)
    features = [f for f in rows.features if not str(f["attributes"].get("AssetType")).startswith("Library")]
    records, skipped = arcgis.parse_each(features, parse, names=("SITEDESCRIPTION", "DESCRIPTION")) if features else ([], [])
    if len(records) > 50 and not any(row["site"] for row in records):
        raise SourceError("no record gives a park number any more")
    skipped += [{"record": row["record"], "name": None, "reason": "no park number", **row["item"]}
                for row in records if row["site"] is None]
    return layer, [row for row in records if row["site"] and arcgis.has_words(wanted, row["name"])], skipped, rows


def by_park(records) -> dict:
    parks: dict = {}
    for record in records:
        parks.setdefault(record["site"], {**{k: v for k, v in record.items() if k != "item"}, "items": []})["items"].append(record["item"])
    return parks


def answer(layers, skipped, rows, warnings, **page) -> Answer:
    extra = page.pop("extra", {})
    extra["sources"] = page.pop("sources", None) or [source(layer.url, layer) for layer in layers]
    return Answer(source_url=layers[0].url, publisher=PUBLISHER, licence=LICENCE, edited=min(layer.edited for layer in layers),
                  edited_means="last refresh of the council's asset lists, not an inspection", skipped=skipped,
                  partial=page.pop("partial", False) or any(row.partial for row in rows),
                  warnings=[*warnings, *(note for row in rows for note in row.warnings), LIMIT], extra=extra, **page)


def parks(args) -> Answer:
    asked = list(dict.fromkeys(arcgis.pick(name, LABELS, "amenity") for name in args.has))
    where, spatial, wanted = scope(args)
    layers, records, skipped, reads = [], [], [], []
    for url in (FURNITURE, BUILDINGS):
        if not any(url in LABELS[name] for name in asked):
            continue
        narrow = list(where)
        if url == FURNITURE:
            labels = sorted({label for name in asked for label in LABELS[name].get(url, ())})
            narrow.append("AssetGroup IN (" + ",".join(map(arcgis.quoted, labels)) + ")")
        layer, found, odd, rows = gather(url, narrow, spatial, wanted)
        layers.append(layer)
        records += found
        skipped += odd
        reads.append(rows)
    results, unstated, shut = [], set(), set()
    for park in by_park(records).values():
        items = park.pop("items")
        matches = {name: [item for item in items if usable(item, name)] for name in asked}
        if not all(matches.values()):
            # Say why a park was left out, but only when nothing else it needs is missing.
            closed = {name for name in asked for item in items if name in item["amenities"] and item["marked_closed"]}
            unsaid = {name for name in asked if name == "playground"
                      for item in items if name in item["amenities"] and item["access"] is None}
            if all(found or name in closed | unsaid for name, found in matches.items()):
                missing = {name for name, found in matches.items() if not found}
                (shut if missing & closed else unstated).add(park["name"])
            continue
        if spatial:
            for item in (item for found in matches.values() for item in found):
                item["distance_m"] = arcgis.distance_m(args.lat, args.lon, item["lat"], item["lon"])
            matches = {name: sorted(found, key=lambda item: item["distance_m"]) for name, found in matches.items()}
        park["found"] = {name: {"count": len(found), **{key: found[0][key] for key in
                                ("label", "description", "lat", "lon", "distance_m") if key in found[0]}}
                         for name, found in matches.items()}
        if spatial:
            park["nearest_m"] = min(entry["distance_m"] for entry in park["found"].values())
        results.append(park)
    results.sort(key=lambda row: (row.get("nearest_m", 0), row["name"].casefold(), row["site"]))
    warnings = [SAME]
    if not results:
        for name in asked:  # nothing here is only an answer while the council still uses these labels
            if not any(arcgis.count(url, f"{'AssetGroup' if url == FURNITURE else 'AssetType'} IN ({','.join(map(arcgis.quoted, labels))})")
                       for url, labels in LABELS[name].items()):
                raise SourceError(f"the council's lists no longer use the label for {name}")
        warnings.insert(0, f"No park in that area has {' and '.join(asked)} recorded under one park number.")
    loose = [f"{name} at {entry['lat']}, {entry['lon']}" for name in asked for entry in skipped
             if "amenities" in entry and usable(entry, name)]
    if loose:
        warnings.append("Also recorded there, but without a park: " + "; ".join(loose[:10]) + ".")
    if shut:
        warnings.append("Left out because the only one is marked closed: " + "; ".join(sorted(shut)) + ".")
    if unstated:
        warnings.append("Playground recorded, but public access is not stated: " + "; ".join(sorted(unstated)) + ".")
    return answer(layers, skipped, reads, warnings, extra={"asked_for": asked}, **arcgis.cut(results, args))


def park(args) -> Answer:
    name = args.park.strip()
    wanted = [] if name.isdigit() else arcgis.words(name, "park")
    where = [f"SITE = {arcgis.quoted(name)}"] if not wanted else [named(wanted)]
    layers, records, skipped, reads, sources, failure = [], [], [], [], [], None
    for url in (FURNITURE, BUILDINGS):
        try:
            layer, found, odd, rows = gather(url, where, {}, wanted)
        except InputError:
            raise
        except (arcgis.nzfetch.FetchError, json.JSONDecodeError, *arcgis.ODD_RECORD) as exc:
            failure = failure or exc
            sources.append(source(url, failure=exc))
            continue
        sources.append(source(url, layer))
        layers.append(layer)
        records += found
        skipped += odd
        reads.append(rows)
    if not layers:
        raise failure
    found = by_park(records)
    if len(found) > 10:
        names = sorted(f"{row['name']} ({row['site']})" for row in found.values())
        raise InputError(f"{len(found)} parks fit that name. Add a word or use a number: {'; '.join(names[:20])}")
    results = sorted(found.values(), key=lambda row: (row["name"].casefold(), row["site"]))
    for row in results:
        row["items"].sort(key=lambda item: (item["amenities"] or ["~"], item["description"] or ""))
    warnings = [f"{entry['title']} were NOT read: {entry['error'][:160]}" for entry in sources if not entry["checked"]]
    if not results:
        if not any(arcgis.count(layer.url) for layer in layers):
            raise SourceError("the council's lists are empty")
        warnings.append("No park of that name or number is in the lists. A park with nothing recorded is not listed.")
    return answer(layers, skipped, reads, warnings, sources=sources, partial=failure is not None, results=results)


def line(row) -> str:
    head = f"{row['name']} ({row['site']}) | {row['address'] or 'no address'} | {row['local_board'] or 'no local board'}"
    if "found" in row:
        near = f" | nearest {row['nearest_m']} m" if "nearest_m" in row else ""
        return head + near + " | " + ", ".join(f"{name} x{entry['count']}" for name, entry in row["found"].items())
    return "\n".join([head, *(f"  {', '.join(item['amenities']) or 'other'} | {item['label']} | {item['description'] or 'no description'} | "
                              f"{item['lat']},{item['lon']}{' | MARKED CLOSED' if item['marked_closed'] else ''}" for item in row["items"])])


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("parks", help="parks that have every amenity asked for")
    one.add_argument("--has", action="append", required=True, metavar="AMENITY", help=f"repeatable: {', '.join(LABELS)}")
    one.add_argument("--board", help='local board, for example "Hibiscus and Bays"')
    one.add_argument("--name", help="words in the park's name")
    arcgis.add_point(one, needed=False)
    one.add_argument("--within", type=arcgis.whole(100, 5000), metavar="METRES", help="distance from the point (default 1000)")
    arcgis.add_paging(one, 20, 100)
    one.set_defaults(run=parks)
    two = sub.add_parser("park", help="everything recorded at one park")
    two.add_argument("park", help="park name, or the council's park number")
    two.set_defaults(run=park)
    for command in (one, two):
        arcgis.add_output(command)
    return parser


def main(argv=None) -> int:
    return arcgis.run(argv, build, (FURNITURE, PUBLISHER, LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
