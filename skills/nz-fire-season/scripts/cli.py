#!/usr/bin/env python3
"""Look up Fire and Emergency New Zealand (FENZ) fire seasons and extra fire bans by place."""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import pathlib
import sys
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Iterator

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

PUBLISHER = "Fire and Emergency New Zealand"
SEASON_HOST = "utility.arcgis.com"
BAN_HOST = "services1.arcgis.com"
# FENZ's public item "FENZ Fire Season Status" (b381ba9bdd4046c2b71a6b1a1e39da78).
SEASON_SERVICE = f"https://{SEASON_HOST}/usrsvcs/servers/b381ba9bdd4046c2b71a6b1a1e39da78/rest/services/FENZ/MapServer"
ZONES_LAYER = f"{SEASON_SERVICE}/27"
TEMPORARY_LAYER = f"{SEASON_SERVICE}/26"
# FENZ's public item "Section 52 Zones - Public View Layer" holds active bans only.
BAN_LAYER = f"https://{BAN_HOST}/dcVyucRsXCQAi3GL/arcgis/rest/services/Section_52_Localities_v2_view/FeatureServer/0"

SEASON_LICENCE = "Not stated on the layer. FENZ's website default is CC BY-NC-ND 4.0, so check with FENZ before commercial use"
BAN_LICENCE = "CC BY-NC 4.0 (non-commercial), attribute Fire and Emergency New Zealand"
LICENCE = f"Fire seasons: {SEASON_LICENCE}. Section 52 bans: {BAN_LICENCE}"

# FENZ's own meaning for each season (fireandemergency.nz, "What are the fire seasons").
SEASONS = {
    "Open": "FENZ: fires may be lit in open air without restriction, unless another ban covers the place",
    "Restricted": "FENZ: a permit is required to light a fire in open air",
    "Prohibited": "FENZ: total ban on lighting fires in open air; FENZ exempts some fire types",
    "Defence": "The layer marks this as a Defence zone and gives no season for it",
}
# Section 52 field -> what FENZ's field label asks about.
ACTIVITIES = {
    "Bonfire": "bonfires",
    "Campfire": "campfires",
    "Cultural_Cooking_Fire": "cultural cooking fires",
    "Pizza_Ovens": "pizza ovens and chimineas",
    "Fire_Pits": "fire pits and braziers",
    "Gas_BBQ": "gas BBQs and heaters",
    "Charcoal_BBQ": "charcoal BBQs and heaters",
    "Incinerators": "incinerators",
    "Fire_Land_Management": "fire for land management",
    "Hot_Works": "hot works",
    "Machinery": "mowers, chainsaws and bushcutters",
    "Vehicles": "tractors, 4WDs and motorbikes/ATVs",
    "Fireworks": "fireworks",
}
ZONE_FIELDS = "Name,Zone_,District,Region,SEASON,LAST_UPDATED"
TEMPORARY_FIELDS = "ALT_ID,RestrictionID,SEASON,STARTDATE,ENDDATE,LAST_UPDATED"
BAN_FIELDS = ",".join(["ZoneName", "FENZDistrictName", "FENZRegionName", "Section52", "Comment",
                       "StatusStartTime", "StatusEndTime", "EditDate", *ACTIVITIES])
SCOPE = ("Covers FENZ fire seasons, temporary zones and Section 52 bans. Does not cover public conservation "
         "land rules (check DOC), council bylaws, smoke rules or today's fire danger.")
NAME_NOTE = ("Matched on FENZ zone names, which are not towns: a town can sit in a zone with a different name and "
             "season. Use `status --lat --lon` for a place.")
COMMENT_NOTE = ("FENZ still publishes this ban as active. If the comment gives an end date that has passed, "
                "check with FENZ whether the ban still applies.")


LAYERS = {ZONES_LAYER: "Fire season by zone", TEMPORARY_LAYER: "Temporary fire zones", BAN_LAYER: "Section 52 bans"}


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, nzfetch.wait_with(code, retry_after)
        self.layer: str | None = None  # the FENZ layer that failed


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


@contextlib.contextmanager
def reading(layer: str) -> Iterator[None]:
    """Make any failure name the layer that was really being read."""
    try:
        yield
    except SkillError as exc:
        if exc.layer is None:
            exc.layer = layer
            exc.args = (f"{exc} (layer: {LAYERS[layer]})",)
        raise


def query(layer: str, fields: str, **extra: Any) -> tuple[list[dict[str, Any]], str]:
    with reading(layer):
        return _query(layer, fields, **extra)


def _query(layer: str, fields: str, **extra: Any) -> tuple[list[dict[str, Any]], str]:
    """Return attribute rows, refusing partial or changed responses."""
    params = {"where": "1=1", "outFields": fields, "returnGeometry": "false", "f": "json", **extra}
    url = f"{layer}/query?{urllib.parse.urlencode(params)}"
    try:
        data = nzfetch.fetch_json(url, timeout=30, allowed_hosts=[SEASON_HOST, BAN_HOST])
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate_limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: FENZ source unavailable: {exc}", exc.retry_after) from exc
    if isinstance(data, dict) and data.get("error"):
        raise SkillError(5, f"FENZ layer returned an error: {str(data['error'])[:200]}")
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise SkillError(6, "FENZ layer did not return a list of records")
    if data.get("exceededTransferLimit"):
        raise SkillError(6, "FENZ layer returned only part of its records")
    wanted = fields.split(",")
    rows = []
    for feature in data["features"]:
        row = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or any(name not in row for name in wanted):
            raise SkillError(6, "FENZ record is missing expected fields; the layer has changed")
        # Copy only the fields asked for: the layer also holds staff names.
        rows.append({name: row[name].strip() if isinstance(row[name], str) else row[name] for name in wanted})
    return rows, url


def fold(text: Any) -> str:
    """Compare names without case or macrons, so Wānaka matches Wanaka."""
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c)).casefold()


def utc(epoch_ms: Any, required: bool = False) -> str | None:
    if epoch_ms is None and not required:
        return None
    if not isinstance(epoch_ms, (int, float)) or isinstance(epoch_ms, bool):
        raise SkillError(6, f"expected a time in epoch milliseconds, got {epoch_ms!r}")
    return datetime.fromtimestamp(epoch_ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def season(value: Any) -> dict[str, str]:
    if value not in SEASONS:
        raise SkillError(6, f"unrecognised fire season {value!r}; the layer has changed")
    return {"season": value, "season_meaning": SEASONS[value]}


def zone_record(row: dict[str, Any]) -> dict[str, Any]:
    return {"zone": row["Name"], "district": row["District"], "region": row["Region"],
            **season(row["SEASON"]), "last_updated": utc(row["LAST_UPDATED"], required=True)}


def temporary_record(row: dict[str, Any]) -> dict[str, Any]:
    return {"zone": row["RestrictionID"] or row["ALT_ID"], **season(row["SEASON"]),
            "starts": utc(row["STARTDATE"], required=True), "ends": utc(row["ENDDATE"], required=True),
            "last_updated": utc(row["LAST_UPDATED"])}


def ban_record(row: dict[str, Any]) -> dict[str, Any]:
    if row["Section52"] != 1:
        raise SkillError(6, "the active-bans layer returned a ban that is not marked active")
    flags = {label: row[name] for name, label in ACTIVITIES.items()}
    if any(value not in (0, 1, None) for value in flags.values()):
        raise SkillError(6, "a Section 52 ban has an unrecognised allowed/not allowed value")
    record = {
        "zone": row["ZoneName"], "district": row["FENZDistrictName"], "region": row["FENZRegionName"],
        "not_allowed": [label for label, value in flags.items() if value == 0],
        "allowed": [label for label, value in flags.items() if value == 1],
        "not_stated": [label for label, value in flags.items() if value is None],
        "comment": row["Comment"], "starts": utc(row["StatusStartTime"]), "ends": utc(row["StatusEndTime"]),
        "last_edited": utc(row["EditDate"], required=True),
    }
    if record["comment"]:
        record["comment_note"] = COMMENT_NOTE
    return record


def nz_coordinate(raw: str, low: float, high: float, name: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{name} must be a number") from exc
    if not math.isfinite(value) or not low <= value <= high:
        raise argparse.ArgumentTypeError(f"{name} must be in New Zealand, between {low:g} and {high:g}")
    return value


def latitude(raw: str) -> float:
    return nz_coordinate(raw, -53, -29, "latitude")


def longitude(raw: str) -> float:
    if raw.startswith("-"):
        return nz_coordinate(raw, -179.9, -175, "longitude")
    return nz_coordinate(raw, 165, 180, "longitude")


def source(url: str, name: str, licence: str) -> dict[str, str]:
    return {"name": name, "source_url": url, "licence": licence}


def cmd_status(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    point = {"geometry": f"{args.lon},{args.lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
             "spatialRel": "esriSpatialRelIntersects"}
    # All three must answer: an Open season can still carry a ban.
    # Each is checked before the next is asked for, so a failure has its own layer's wait.
    with reading(ZONES_LAYER):
        zone_rows, zone_url = query(ZONES_LAYER, ZONE_FIELDS, **point)
        zones = [zone_record(row) for row in zone_rows]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with reading(TEMPORARY_LAYER):
        temporary_rows, temporary_url = query(TEMPORARY_LAYER, TEMPORARY_FIELDS, **point)
        temporary = [row for row in map(temporary_record, temporary_rows) if row["starts"] <= now <= row["ends"]]
    with reading(BAN_LAYER):
        ban_rows, ban_url = query(BAN_LAYER, BAN_FIELDS, **point)
        bans = [ban_record(row) for row in ban_rows]
    result = {"latitude": args.lat, "longitude": args.lon, "zones": zones, "temporary_zones": temporary,
              "section_52_bans": bans, "scope": SCOPE}
    if not zones:
        result["season"] = "unknown"
        result["reason"] = "No FENZ fire zone covers this point. It may be offshore."
    meta = {"source_url": zone_url, "latest_data": max((z["last_updated"] for z in zones), default=None), "sources": [
        source(zone_url, "Fire season by zone", SEASON_LICENCE),
        source(temporary_url, "Temporary fire zones", SEASON_LICENCE),
        source(ban_url, "Section 52 bans", BAN_LICENCE)]}
    lines = [f"Fire season at {args.lat}, {args.lon}"]
    lines += zone_lines(zones) or [f"- Season unknown. {result['reason']}"]
    lines += [f"- Temporary zone {t['zone']}: {t['season']} from {t['starts']} to {t['ends']}. {t['season_meaning']}" for t in temporary]
    lines += ban_lines(bans) or ["- No active Section 52 ban is published for this point"]
    return [result], meta, [*lines, SCOPE]


def zone_lines(zones: list[dict[str, Any]]) -> list[str]:
    return [f"- {z['zone']}: {z['season']} (updated {z['last_updated']}). {z['season_meaning']}" for z in zones]


def ban_lines(bans: list[dict[str, Any]]) -> list[str]:
    lines = []
    for ban in bans:
        lines.append(f"- Section 52 ban, {ban['zone']}: not allowed: {', '.join(ban['not_allowed']) or 'nothing flagged'} "
                     f"(edited {ban['last_edited']})")
        if ban["comment"]:
            lines += [f"  FENZ comment: {ban['comment']}", f"  {COMMENT_NOTE}"]
    return lines


def pick(rows: list[dict[str, Any]], field: str, wanted: str) -> list[dict[str, Any]]:
    """Filter on an exact published value; an unknown value is an error, not an empty list."""
    values = sorted({row[field] for row in rows if row[field]})
    if fold(wanted) not in map(fold, values):
        raise SkillError(2, f"unknown {field} {wanted!r}; published values: {', '.join(values)}")
    return [row for row in rows if fold(row[field]) == fold(wanted)]


def cmd_zones(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    rows, url = query(ZONES_LAYER, ZONE_FIELDS)
    if not rows:
        raise SkillError(6, "FENZ returned no fire zones")
    zones = everything = sorted(map(zone_record, rows), key=lambda z: z["zone"] or "")
    if args.region:
        zones = [z for z in zones if z in pick(everything, "region", args.region)]
    if args.district:
        zones = [z for z in zones if z in pick(everything, "district", args.district)]
    if args.season:
        zones = [z for z in zones if z["season"].casefold() == args.season.casefold()]
    if args.name:
        if not any(fold(args.name) in fold(z["zone"]) for z in everything):
            raise SkillError(2, f"no FENZ zone name contains {args.name!r}. {NAME_NOTE}")
        zones = [z for z in zones if fold(args.name) in fold(z["zone"])]
    meta = {"source_url": url, "latest_data": max(z["last_updated"] for z in everything),
            "zones_published": len(everything), "zones_matching": len(zones), "complete": True, "licence": SEASON_LICENCE}
    if args.name:
        meta["note"] = NAME_NOTE
    return zones, meta, [f"{len(zones)} of {len(everything)} FENZ fire zones", *zone_lines(zones), *([NAME_NOTE] if args.name else []),
                         "A zone can also have a Section 52 ban; see `restrictions`."]


def cmd_restrictions(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    rows, url = query(BAN_LAYER, BAN_FIELDS)
    with reading(BAN_LAYER):
        everything = sorted(map(ban_record, rows), key=lambda b: b["zone"] or "")
    bans = everything
    if args.name:
        bans = [b for b in everything if fold(args.name) in fold(f"{b['zone']} {b['district']} {b['comment']}")]
        if not bans:
            raise SkillError(2, f"no active Section 52 ban mentions {args.name!r}. That does not mean the place has "
                                "no ban; use `status --lat --lon` to check it")
    meta = {"source_url": url, "latest_data": max((b["last_edited"] for b in everything), default=None),
            "bans_published": len(everything), "bans_matching": len(bans), "complete": True, "licence": BAN_LICENCE}
    return bans, meta, [f"{len(bans)} of {len(everything)} active Section 52 bans", *ban_lines(bans)]


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="FENZ fire seasons, permit zones and Section 52 bans (read-only)")
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="fire season and extra bans at a point")
    status.add_argument("--lat", type=latitude, required=True, help="WGS84 latitude, for example -44.70")
    status.add_argument("--lon", type=longitude, required=True, help="WGS84 longitude, for example 169.13")
    status.set_defaults(func=cmd_status)
    zones = sub.add_parser("zones", help="list FENZ fire zones and their season")
    zones.add_argument("--name", help="text in the zone name")
    zones.add_argument("--district", help="exact FENZ district")
    zones.add_argument("--region", help="exact FENZ region, for example 'Te Ihu'")
    zones.add_argument("--season", type=str.capitalize, choices=list(SEASONS))
    zones.set_defaults(func=cmd_zones)
    restrictions = sub.add_parser("restrictions", help="list active Section 52 bans, for example on fireworks")
    restrictions.add_argument("--name", help="text in the zone, district or FENZ comment")
    restrictions.set_defaults(func=cmd_restrictions)
    for command in (status, zones, restrictions):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(build_parser(), argv)
        results, details, lines = args.func(args)
    except SkillError as exc:
        if "--json" in argv:
            meta = provenance(exc.layer or ZONES_LAYER, PUBLISHER, licence=BAN_LICENCE if exc.layer == BAN_LAYER else LICENCE)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-fire-season: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.code
    meta = provenance(details.pop("source_url"), PUBLISHER, licence=details.pop("licence", LICENCE), latest_data=details.pop("latest_data"))
    meta.update(details)
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
    else:
        print("\n".join([*lines, f"Source: {PUBLISHER}, {meta['source_url']}", f"Retrieved {meta['retrieved_at']}. Times are UTC.",
                         f"Terms: {meta['licence']}"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
