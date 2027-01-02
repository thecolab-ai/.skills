#!/usr/bin/env python3
"""Find public barbecues and picnic tables in Christchurch and Queenstown Lakes parks."""
from __future__ import annotations

import re
import sys
from collections import Counter

import gis

CCC = "https://gis.ccc.govt.nz/server/rest/services/OpenData/Furniture/FeatureServer"
QLDC = "https://services1.arcgis.com/9YyqaQtDdDR8tupG/arcgis/rest/services/QLDC_Parks_Assets/FeatureServer"
QLDC_PAGE = "https://www.arcgis.com/home/item.html?id=ee6454c046504704a2cd64706850416b"
QLDC_COLUMNS = {"record_id": ("objectid", "count"), "site": ("SITENME", "text"), "road": ("ROAD", "text"), "locality": ("SUBLOC", "text"),
                "ward": ("WARD", "text"), "service_status": ("ASSTAT", "text"), "operating_status": ("OPSTAT", "text"),
                "last_edited": ("EditDate", "past_time")}
LAYERS = {
    ("christchurch", "bbq"): gis.Layer(
        url=f"{CCC}/3", page="https://www.arcgis.com/home/item.html?id=2b3e3159b04d4fa1b483c9da86966677",
        publisher="Christchurch City Council", key="BarbecueID",
        columns={"record_id": ("BarbecueID", "count"), "site": ("SiteName", "text"), "fuel": ("Fueltype", "text"),
                 "coin_operated": ("CoinOperated", "text"), "shelter": ("Shelter", "text"), "cooking_plates": ("NumberOfCookingPlates", "count"),
                 "service_status": ("ServiceStatus", "text"), "owner": ("Ownership", "text"), "position": ("AssetLongDescription", "text"),
                 "surveyed": ("SurveyDate", "past_day")},
        required=("service_status",), changed="SurveyDate", changed_means="newest barbecue survey. The council publishes no edit date for these",
        stale_days=730),
    ("christchurch", "table"): gis.Layer(
        url=f"{CCC}/7", page="https://www.arcgis.com/home/item.html?id=34d4d5cd332f471288c02b09fe838be9",
        publisher="Christchurch City Council", key="PicnicTableID",
        columns={"record_id": ("PicnicTableID", "count"), "site": ("SiteName", "text"), "service_status": ("ServiceStatus", "text"),
                 "owner": ("Ownership", "text"), "position": ("AssetLongDescription", "text"), "surveyed": ("SurveyDate", "past_day"),
                 "last_edited": ("LastEditDate", "past_time")},
        required=("service_status",), changed="LastEditDate", stale_days=365),
    ("queenstown-lakes", "bbq"): gis.Layer(
        url=f"{QLDC}/13", page=QLDC_PAGE, publisher="Queenstown Lakes District Council", key="objectid",
        columns={**QLDC_COLUMNS, "fuel": ("FUEL", "text"), "burners": ("BURNNM", "text"), "condition": ("COND", "text"),
                 "condition_date": ("CONDDATE", "past_day")},
        required=("site", "service_status"), changed="EditDate", stale_days=365),
    ("queenstown-lakes", "table"): gis.Layer(
        url=f"{QLDC}/3", page=QLDC_PAGE, publisher="Queenstown Lakes District Council", key="objectid", columns=QLDC_COLUMNS,
        required=("service_status",), changed="EditDate", stale_days=365),
}
# What the codes in the Queenstown Lakes layers stand for, from the layers' own description
CODES = {
    "fuel": {"01": "Electric", "02": "Gas Tank", "03": "Reticulated Gas", "04": "Solid Fuel", "97": "Other"},
    "burners": {f"{n:02}": n for n in range(1, 11)},
    "service_status": {"01": "Abandoned or Disused", "02": "In Use", "03": "Removed", "04": "To Be Determined"},
    "operating_status": {"01": "On", "02": "Off"},
}
TABLES = "SUBTYPE = 1"  # the Queenstown Lakes furniture layer also holds seats
QUEENSTOWN = (168.10, -45.60, 169.70, -43.90)
FUELS = {"electric": ("Electric",), "gas": ("Gas", "Gas Tank", "Reticulated Gas"), "wood": ("Open Fire", "Solid Fuel")}
PLACE = ("record_id", "park", "road", "locality", "ward")
FIELDS = {
    "bbq": (*PLACE, "fuel", "coin_operated", "shelter", "cooking_plates", "burners", "picnic_tables_in_park", "service_status", "operating_status",
            "condition", "condition_date", "owner", "position", "surveyed", "last_edited"),
    "table": (*PLACE, "service_status", "operating_status", "owner", "position", "surveyed", "last_edited"),
}
NOTES = ("These are council asset records. They do not show whether a barbecue works, is free or is open today.",
         "They say nothing about fire bans or permits, which matter for wood fires.")


def build() -> gis.Parser:
    parser = gis.Parser(description=__doc__)
    parser.add_argument("--council", required=True, choices=("christchurch", "queenstown-lakes"))
    parser.add_argument("--show", choices=("bbq", "table"), default="bbq", help="barbecues (default) or picnic tables")
    parser.add_argument("--park", help='park name or part of one, such as "Avon Park" or "Groynes"')
    parser.add_argument("--fuel", choices=tuple(FUELS), help="barbecues only. wood: open fire or solid fuel")
    parser.add_argument("--include-out-of-service", action="store_true", help="also list what is recorded as removed, disused or switched off")
    gis.add_place(parser, radius=1500)
    gis.add_paging(parser)
    return parser


def plain(site: str | None) -> str | None:
    """The name in "PRK_0701 - Avon Park", without the register code."""
    return re.sub(r"^[A-Z]+_\d+\s*-\s*", "", site or "").strip() or None


def decode(row: dict) -> dict:
    """Queenstown Lakes codes in words. A code without a published meaning is null and named, never guessed."""
    for name, meanings in CODES.items():
        code = row.get(name)
        if code is not None:
            row[name] = meanings.get(code)
            if code not in meanings:
                row.setdefault("source_errors", {})[name] = code
    return row


def records(council: str, show: str, where: str = "1=1", area=None, shapes: bool = True) -> gis.Found:
    coded = council == "queenstown-lakes"
    if coded and show == "table":
        where = f"{TABLES} AND {where}"
    found = gis.read(LAYERS[council, show], where=where, area=area, shapes=shapes)
    for row in found.rows:
        if coded:
            decode(row)
    return found


def usable(row: dict) -> bool:
    return row["service_status"] in ("In Service", "In Use") and row.get("operating_status") in (None, "On")


def add_tables(rows: list[dict], council: str, found: gis.Found) -> None:
    """How many picnic tables in use are recorded in each barbecue's park. Without the list the barbecues still stand."""
    sites = sorted({r["site"] for r in rows} - {None})
    if not sites:
        return
    column = LAYERS[council, "table"].columns["site"][0]
    try:
        tables = records(council, "table", f"{column} IN ({','.join(map(gis.quoted, sites))})", shapes=False)
    except (gis.nzfetch.FetchError, gis.SourceError, ValueError) as error:
        found.warnings.append(f"The picnic table list could not be read, so picnic_tables_in_park is missing: {error}")
        return
    found.warnings += [f"picnic tables: {w}" for w in tables.warnings]
    if tables.warnings or any(not t["site"] or {"service_status", "operating_status"}.intersection(t.get("source_errors", {}))
                              for t in tables.rows):
        found.warnings.append("Picnic table locations or statuses are incomplete, so park counts are unknown.")
        return
    count = Counter(t["site"] for t in tables.rows if usable(t))
    for row in rows:
        row["picnic_tables_in_park"] = count[row["site"]] if row["site"] else None


def handle(args) -> dict:
    gis.check_paging(args)
    notes, extra = NOTES if args.show == "bbq" else ("These are council asset records and can be years old.",), {"council": args.council, "show": args.show}
    if args.council == "queenstown-lakes" and args.address is not None:
        raise gis.InvalidInput("--address works for Christchurch only. For Queenstown Lakes give --lat and --lon")
    if args.fuel and args.show == "table":
        raise gis.InvalidInput("--fuel is for barbecues, not picnic tables")
    layer = LAYERS[args.council, args.show]
    area = gis.where_from(args, QUEENSTOWN if args.council == "queenstown-lakes" else gis.CHRISTCHURCH, max_radius=20_000)
    parks = None
    if args.park is not None:
        words, column = gis.fold(args.park), layer.columns["site"][0]
        # A park with tables and no barbecue is a real park, so both lists count as known names.
        known = {plain(s) for show in ("bbq", "table") for s in gis.distinct(LAYERS[args.council, show].url, column)} - {None}
        parks = extra["parks_matched"] = sorted(p for p in known if words and words in gis.fold(p))
        if not parks:
            main_words = set(words.split()) - gis.PLAIN_WORDS
            near = sorted(p for p in known if main_words & set(gis.fold(p).split()))
            raise gis.InvalidInput(f"{layer.publisher} records no barbecue or picnic table in a park like {args.park!r}. "
                                   "That does not show that there is none. Check the spelling or search by place"
                                   + (f". Parks with a word in common: {'; '.join(near[:12])}" if near else ""))
    found = records(args.council, args.show, area=area)
    rows = found.rows
    for row in rows:
        row["park"] = plain(row["site"])
    if parks is not None:
        rows = [r for r in rows if r["park"] in parks]
    if args.fuel:
        extra["fuel_not_recorded"] = sum(r["fuel"] in (None, "Unknown", "Not Applicable", "Other") for r in rows)
        rows = [r for r in rows if r["fuel"] in FUELS[args.fuel]]
    if not args.include_out_of_service:
        kept = [r for r in rows if usable(r)]
        extra["out_of_service_hidden"] = len(rows) - len(kept)
        rows = kept
    if args.show == "bbq":
        add_tables(rows, args.council, found)
    if not rows:
        what = "barbecue" if args.show == "bbq" else "picnic table"
        extra["no_match"] = f"The council's records show no such {what} there. A newer or privately owned one may be missing"
    rows.sort(key=lambda r: (r.get("distance_m", 0), r["park"] or "~", r["record_id"]))
    fields = FIELDS[args.show]
    rows = [{**{k: r.get(k) for k in fields}, **{k: v for k, v in r.items() if k not in fields and k != "site"}} for r in rows]
    return gis.answer(args, layer, found, rows, latest=gis.newest(layer), area=area, notes=notes, extra=extra)


def headline(row: dict) -> str:
    what = f"{row['fuel'] or 'fuel not recorded'} barbecue" if "fuel" in row else "picnic table"
    return f"{row['park'] or 'Park not recorded'}: {what}, {row['service_status'] or 'status not recorded'}"


def main(argv=None) -> int:
    words = sys.argv[1:] if argv is None else argv
    council = "queenstown-lakes" if any(w in ("queenstown-lakes", "--council=queenstown-lakes") for w in words) else "christchurch"
    return gis.run(argv, LAYERS[council, "table" if "table" in words or "--show=table" in words else "bbq"], build(), handle, headline)


if __name__ == "__main__":
    raise SystemExit(main())
