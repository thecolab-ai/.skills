#!/usr/bin/env python3
"""Published freedom camping and dog control areas at a point in New Zealand."""
from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402
from sources import BOUNDARIES, CAMPING, CHECKED, DOC, DOGS  # noqa: E402

SKILL = "nz-camping-dog-rules"
BOUNDARY_PUBLISHER = "Stats NZ"
DOC_NAME = "Department of Conservation"
NZ_TZ = ZoneInfo("Pacific/Auckland")
TIMEOUT = 15
MAX_WITHIN = 2000
COAST_METRES = 2000
STALE_DAYS = 365
OUTSIDE = "Area Outside Territorial Authority"
NOT_PERMISSION = "This is not permission. Signs, other bylaws, reserve rules and landowner rules can also apply."


class SourceError(Exception):
    def __init__(self, code: int, message: str, *, url: str, publisher: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.url, self.publisher, self.retry_after = code, url, publisher, retry_after


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def nz_now() -> datetime:
    return datetime.now(NZ_TZ)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def clean(value: Any) -> str | None:
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", str(value))) if value is not None else ""
    return re.sub(r"[\s​]+", " ", text).strip() or None


def nz_date(stamp: Any) -> str | None:
    if stamp is None:
        return None
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).astimezone(NZ_TZ).date().isoformat()


# --- network ---------------------------------------------------------------


def request(url: str, publisher: str, form: dict[str, Any]) -> dict[str, Any]:
    host, base = urllib.parse.urlsplit(url).hostname, url.removesuffix("/query")
    try:
        payload = nzfetch.fetch_json(url, data=urllib.parse.urlencode(form).encode(), timeout=TIMEOUT)
    except nzfetch.RateLimited as exc:
        raise SourceError(4, f"{host} is rate-limiting requests; try again later", url=base, publisher=publisher, retry_after=exc.retry_after) from None
    except nzfetch.Blocked:
        raise SourceError(4, f"{host} blocked this request", url=base, publisher=publisher) from None
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        status = re.search(r"HTTP \d{3}", str(exc))
        reason = f"rejected the request ({status.group(0) if status else 'not JSON'})" if code == 6 else f"is unavailable ({status.group(0) if status else 'network error or timeout'})"
        raise SourceError(code, f"{host} {reason}", url=base, publisher=publisher) from None
    if not isinstance(payload, dict):
        raise SourceError(6, f"the {publisher} map returned an unexpected format", url=base, publisher=publisher)
    if payload.get("error"):
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        raise SourceError(5 if isinstance(code, int) and code >= 500 else 6, f"the {publisher} map refused the request (code {code}); the layer may have changed", url=base, publisher=publisher)
    return payload


def rows_at(url: str, publisher: str, fields: list[str], lat: float, lon: float, within: int) -> list[dict[str, Any]]:
    form: dict[str, Any] = {
        "f": "json", "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(fields), "returnGeometry": "false",
    }
    if within:
        form.update(distance=within, units="esriSRUnit_Meter")
    payload = request(url + "/query", publisher, form)
    features = payload.get("features")
    if not isinstance(features, list):
        raise SourceError(6, f"the {publisher} map returned an unexpected format", url=url, publisher=publisher)
    if payload.get("exceededTransferLimit"):
        raise SourceError(6, f"the {publisher} map returned only part of the areas; use a smaller --within", url=url, publisher=publisher)
    rows = [f.get("attributes") for f in features if isinstance(f, dict)]
    if len(rows) != len(features) or any(not isinstance(r, dict) or any(f not in r for f in fields) for r in rows):
        raise SourceError(6, f"the {publisher} map is missing expected fields", url=url, publisher=publisher)
    return rows


def councils_within(lat: float, lon: float, within: int) -> set[str]:
    field = "TALB2026_V1_00_NAME"
    names = {str(r[field]) for r in rows_at(BOUNDARIES, BOUNDARY_PUBLISHER, [field], lat, lon, within)} - {OUTSIDE}
    return {"Auckland" if n.endswith("Local Board Area") else n for n in names}


def councils_at(lat: float, lon: float, within: int) -> tuple[list[str], list[str], bool]:
    """Councils whose area holds the point, then others within the distance asked for.

    Beaches below the tide line fall outside every council, so look 2 km around those.
    """
    here = councils_within(lat, lon, 0)
    if not here:
        return sorted(councils_within(lat, lon, COAST_METRES)), [], True
    return sorted(here), sorted(councils_within(lat, lon, within) - here) if within else [], False


# --- areas -----------------------------------------------------------------


def source_fields(cfg: dict[str, Any]) -> list[str]:
    fields = [cfg["name"], cfg["rule"], *cfg["details"], *cfg["dates"]] if cfg["name"] else [cfg["rule"], *cfg["details"], *cfg["dates"]]
    fields += [cfg[k] for k in ("removed", "link") if k in cfg]
    fields += [cfg[k][0] for k in ("keep", "replaced") if k in cfg]
    return list(dict.fromkeys(fields))


def area(row: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    rule = clean(row[cfg["rule"]])
    if "rule_words" in cfg:
        rule = cfg["rule_words"].get((rule or "")[:1])
    item: dict[str, Any] = {"name": clean(row[cfg["name"]]) if cfg["name"] else None, "rule": rule}
    if rule is None:
        item["rule_note"] = "The map gives no rule for this area. Read the bylaw."
    details = {label: clean(row[field]) for field, label in cfg["details"].items() if clean(row[field])}
    dates = {label: nz_date(row[field]) for field, label in cfg["dates"].items() if row[field] is not None}
    if details:
        item["details"] = details
    if dates:
        item["dates"] = dates
    if "link" in cfg and clean(row[cfg["link"]]):
        item["bylaw_link"] = clean(row[cfg["link"]])
    if "replaced" in cfg and clean(row[cfg["replaced"][0]]) == cfg["replaced"][1]:
        item["cites_replaced_bylaw"] = True
    return item


def split_in_force(rows: list[dict[str, Any]], cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    keep = []
    for row in rows:
        removed = "removed" in cfg and row[cfg["removed"]] is not None
        status_ok = "keep" not in cfg or clean(row[cfg["keep"][0]]) in cfg["keep"][1]
        if status_ok and not removed:
            keep.append(row)
    return keep, len(rows) - len(keep)


def read_source(cfg: dict[str, Any], publisher: str, lat: float, lon: float, within: int) -> dict[str, Any]:
    fields = source_fields(cfg)
    here, left_out = split_in_force(rows_at(cfg["url"], publisher, fields, lat, lon, 0), cfg)
    areas: list[dict[str, Any]] = []
    for row in here:
        item = {"match": "at_point", **area(row, cfg)}
        if item not in areas:
            areas.append(item)
    if within:
        near, left_out = split_in_force(rows_at(cfg["url"], publisher, fields, lat, lon, within), cfg)
        for row in near:
            item = area(row, cfg)
            if {"match": "at_point", **item} not in areas and {"match": "nearby", "within_metres": within, **item} not in areas:
                areas.append({"match": "nearby", "within_metres": within, **item})
    info = request(cfg["url"], publisher, {"f": "json"})
    edited = info.get("editingInfo") or {}
    data_date = nz_date(edited.get("dataLastEditDate") or edited.get("lastEditDate"))
    warnings = list(cfg.get("notes", []))
    if left_out:
        warnings.append(f"{left_out} mapped area(s) here were left out because the source marks them proposed, removed or without a status.")
    if any(a.get("cites_replaced_bylaw") for a in areas):
        warnings.append(f"Areas marked cites_replaced_bylaw name an older bylaw. The bylaw in force is {cfg['bylaw'][0]}.")
    if data_date is None:
        warnings.append("The source does not publish an edit date for this map.")
    elif (nz_now().date() - datetime.fromisoformat(data_date).date()).days > STALE_DAYS:
        warnings.append(f"The map was last edited on {data_date}.")
    return {"areas": areas, "data_date": data_date, "source_description": clean(info.get("description")), "warnings": warnings}


def record_for(kind: str, publisher: str, council: str | None, cfg: dict[str, Any], lat: float, lon: float, within: int) -> dict[str, Any]:
    status, note = cfg["map_check"]
    record: dict[str, Any] = {
        "kind": kind, "council": council, "publisher": publisher, "source_url": cfg["url"],
        "bylaw": {"title": cfg["bylaw"][0], "url": cfg["bylaw"][1]},
        "map_check": {"status": status, "note": note, "checked": CHECKED},
    }
    if "licence" in cfg:
        record["licence"] = cfg["licence"]
    try:
        found = read_source(cfg, publisher, lat, lon, within)
    except SourceError as exc:
        return {**record, "status": "source_failed", "areas": [], "error": {"code": exc.code, "message": str(exc), "retry_after": exc.retry_after}, "message": "This map could not be read, so its rules are unknown here."}
    here = [a for a in found["areas"] if a["match"] == "at_point"]
    if here:
        state, message = "areas_found", f"{len(here)} published area(s) cover this point. {NOT_PERMISSION}"
    else:
        state = "no_area_at_point"
        message = f"The map was read and shows no area at this exact point. That does not mean no rule applies. {NOT_PERMISSION}"
    return {**record, "status": state, "message": message, **found, "retrieved_at": utc_now()}


def cmd_rules(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    lat, lon, within = args.lat, args.lon, args.within
    if not (math.isfinite(lat) and math.isfinite(lon) and -53 <= lat <= -29 and (165 <= lon <= 180 or -180 <= lon <= -175)):
        raise InputError("the point is not in New Zealand; give --lat (about -34 to -47) and --lon (about 166 to 179)")
    if not 0 <= within <= MAX_WITHIN:
        raise InputError(f"--within must be from 0 to {MAX_WITHIN} metres")
    kind = args.command
    councils, neighbours, offshore = councils_at(lat, lon, within)
    meta = provenance(BOUNDARIES, BOUNDARY_PUBLISHER, licence="CC BY 4.0")
    sources = CAMPING if kind == "camping" else DOGS
    results = []
    for council in [*councils, *neighbours]:
        if council in sources:
            results.append(record_for(kind, f"{council} Council", council, sources[council], lat, lon, within))
        else:
            results.append(no_map(kind, council))
    if not councils:
        results.append(no_map(kind, None))
    if kind == "camping":
        results.append(record_for(kind, DOC_NAME, None, DOC, lat, lon, within))
    for record in results:
        record["point"] = {"lat": lat, "lon": lon}
        if record["council"] in neighbours:
            record["point_note"] = f"The point is not in this council's area, but the area starts within {within} metres of it."
        elif offshore and councils:
            record["point_note"] = "The point is outside every council boundary, such as below the tide line. Councils within 2 km were checked."
    read = [r for r in results if r["status"] in ("areas_found", "no_area_at_point")]
    failed = [r for r in results if r["status"] == "source_failed"]
    if failed and not read:
        error = failed[0]["error"]
        raise SourceError(error["code"], error["message"], url=failed[0]["source_url"], publisher=failed[0]["publisher"], retry_after=error["retry_after"])
    return results, meta


def no_map(kind: str, council: str | None) -> dict[str, Any]:
    what = "freedom camping" if kind == "camping" else "dog control"
    where = f"{council} Council" if council else "a council at this point"
    return {
        "kind": kind, "council": council, "status": "no_map_found", "areas": [],
        "message": f"No map found: this skill has no {what} map for {where}. Rules may still apply, so check the council's bylaw.",
    }


def cmd_coverage(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    rows = [{"kind": "camping", "council": None, "publisher": DOC_NAME, "cfg": DOC}]
    rows += [{"kind": k, "council": c, "publisher": f"{c} Council", "cfg": cfg} for k, table in (("camping", CAMPING), ("dogs", DOGS)) for c, cfg in table.items()]
    results = []
    for row in rows:
        cfg = row.pop("cfg")
        status, note = cfg["map_check"]
        results.append({**row, "source_url": cfg["url"], "bylaw": {"title": cfg["bylaw"][0], "url": cfg["bylaw"][1]}, "map_check": {"status": status, "note": note, "checked": CHECKED}, "licence": cfg.get("licence")})
    return results, provenance(BOUNDARIES, BOUNDARY_PUBLISHER, licence="CC BY 4.0")


def print_human(command: str, results: list[dict[str, Any]], meta: dict[str, str]) -> None:
    for r in results:
        title = r.get("publisher") or (f"{r['council']} Council" if r.get("council") else "No council")
        if command == "coverage":
            print(f"{r['kind']}: {title} ({r['bylaw']['title']}; map check: {r['map_check']['status']})")
            continue
        print(f"{title} [{r['status']}]\n  {r['message']}")
        for a in r["areas"]:
            place = "At this point" if a["match"] == "at_point" else f"Within {a['within_metres']} m"
            print(f"  {place}: {a['name'] or 'unnamed area'}: {a['rule'] or 'no rule given'}")
            for label, value in [*a.get("details", {}).items(), *a.get("dates", {}).items()]:
                print(f"    {label}: {value}")
            if a.get("cites_replaced_bylaw"):
                print("    cites a bylaw that has been replaced")
        if r.get("error"):
            print(f"  {r['error']['message']}")
        if r.get("source_description"):
            print(f"  From the map's description: {r['source_description']}")
        for warning in r.get("warnings", []):
            print(f"  Note: {warning}")
        if r.get("bylaw"):
            print(f"  Map check: {r['map_check']['note']}")
            print(f"  Bylaw: {r['bylaw']['title']} {r['bylaw']['url']}")
            print(f"  Source: {r['source_url']} (map edited {r.get('data_date') or 'date not published'})")
        if r.get("point_note"):
            print(f"  {r['point_note']}")
    print(f"Council boundaries: {meta['publisher']} {meta['source_url']} (retrieved {meta['retrieved_at']})")


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Published freedom camping and dog control areas at a point in New Zealand")
    sub = parser.add_subparsers(dest="command", required=True)
    camping = sub.add_parser("camping", help="freedom camping areas at a point")
    dogs = sub.add_parser("dogs", help="dog control areas at a point")
    for command in (camping, dogs):
        command.add_argument("--lat", type=float, required=True, help="latitude, WGS84, e.g. -43.628")
        command.add_argument("--lon", type=float, required=True, help="longitude, WGS84, e.g. 172.727")
        command.add_argument("--within", type=int, default=0, help=f"also list areas within this many metres (0 to {MAX_WITHIN})")
    coverage = sub.add_parser("coverage", help="list maps, bylaws and how current each map looks")
    for command in (camping, dogs, coverage):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta, retry = provenance(BOUNDARIES, BOUNDARY_PUBLISHER, licence="CC BY 4.0"), None
    try:
        args = build_parser().parse_args(argv)
        results, meta = cmd_coverage(args) if args.command == "coverage" else cmd_rules(args)
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            print_human(args.command, results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except SourceError as exc:
        code, message, retry = exc.code, str(exc), exc.retry_after
        meta = provenance(exc.url, exc.publisher)
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry), indent=2, ensure_ascii=False))
    else:
        print(f"{SKILL}: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
