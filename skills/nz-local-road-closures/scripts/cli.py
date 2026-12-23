#!/usr/bin/env python3
"""Local road closures and restrictions listed by Tararua, Gisborne and Waitaki district councils."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import time
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402

NZ = ZoneInfo("Pacific/Auckland")
SOURCE_URL = "https://www.arcgis.com/"
PUBLISHER = "Tararua, Gisborne and Waitaki district councils"
ALLOWED_HOSTS = frozenset({"services-ap1.arcgis.com", "services7.arcgis.com", "services6.arcgis.com"})
TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 8_000_000
PAGE_LIMIT = 10
SYNC_STALE_HOURS = 48
OLD_ROW_DAYS = 180
CATEGORIES = ("closed", "heavy", "restricted", "planned", "caution", "unknown")
STATE_HIGHWAY = re.compile(r"^\s*(sh|state\s+highway)\s*-?\s*\d+", re.I)

# `fields` lists every column requested. Staff columns (added_by, chgd_by) are never asked for.
# `statuses` holds only values seen in the source; any other value becomes "unknown", never "closed".
COUNCILS: dict[str, dict[str, Any]] = {
    "tararua": {
        "name": "Tararua District Council",
        "url": "https://services-ap1.arcgis.com/ry1jWJjaLhqVCFK6/arcgis/rest/services/tdc_ramm_road_status/FeatureServer/0",
        "item": "0aa6fae8d0c74ee0b468bc0a7cfb109b",
        "licence": "CC BY (version not stated)",
        "id": "FID",
        "fields": ("FID", "road_name", "start_m", "end_m", "start_name", "end_name", "notes", "issue",
                   "Stats_Text", "Road_Statu", "added_on", "chgd_on"),
        "statuses": {"RC": "closed", "CHT": "heavy", "FWD": "restricted"},
    },
    "gisborne": {
        "name": "Gisborne District Council",
        "url": "https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/GDC_Road_Closure_Lines/FeatureServer/0",
        "item": "d7e21cccf3c346d4bd68b73239e2ace6",
        "licence": "CC BY 4.0",
        "id": "OBJECTID",
        "fields": ("OBJECTID", "road_id", "road_status", "type", "cause", "description", "start_date", "end_date",
                   "start_km", "end_km", "added_on", "update_date", "expected_resolution"),
        "statuses": {"Road Closed": "closed", "Closed to Heavy traffic": "heavy", "Residents Only": "restricted"},
    },
    "waitaki": {
        "name": "Waitaki District Council",
        "url": "https://services6.arcgis.com/18uRagbQ26OU6noY/arcgis/rest/services/Current_Road_Closures_Public_View/FeatureServer/0",
        "item": "f9537c3dcb654b94b4fd6238374cc74d",
        "licence": "CC BY-SA 4.0",
        "id": "OBJECTID",
        "fields": ("OBJECTID", "impact", "rdName", "reason", "comments", "upd_received", "exp_resolution",
                   "rdClosureAt", "isReopen"),
        # The council has no status column, only the kind of closure.
        "statuses": {"Unplanned": "closed", "Planned": "planned", "Caution": "caution"},
    },
}
NOT_LISTED = "This does not mean any road is open: a council may not have listed a closure yet."


class CLIError(Exception):
    def __init__(self, message: str, code: int, *, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CLIError(message, 2)


def now() -> datetime:
    return datetime.now(timezone.utc)


def get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    # ArcGIS keeps copies of replies by address, and an old copy would hide a list that has just changed.
    query = urllib.parse.urlencode({**params, "f": "json", "_": time.time_ns()})
    try:
        body, _content_type, _final = nzfetch.fetch_bytes(
            f"{url}?{query}", timeout=TIMEOUT_SECONDS,
            accept="application/json", expect_json=True, allowed_hosts=ALLOWED_HOSTS, max_bytes=MAX_RESPONSE_BYTES)
    except nzfetch.RateLimited as exc:
        raise CLIError("network error: rate limited", 4, retry_after=exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise CLIError("network error: access blocked", 4) from exc
    except nzfetch.UnexpectedReply as exc:
        raise CLIError("the council's data service rejected the request, so its address or layout may have changed", 6) from exc
    except nzfetch.FetchError as exc:
        raise CLIError("network error: the council's data service is unavailable", 5) from exc
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CLIError("the council's data service did not return JSON", 6) from exc
    if not isinstance(payload, dict):
        raise CLIError("the council's data service returned an unexpected shape", 6)
    if "error" in payload:
        status = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        if status in (401, 403, 429, 498, 499):
            raise CLIError(f"network error: access refused (ArcGIS error {status})", 4)
        if isinstance(status, int) and status >= 500:
            raise CLIError(f"network error: the council's data service is unavailable (ArcGIS error {status})", 5)
        raise CLIError(f"the council's data layout has changed (ArcGIS error {status})", 6)
    return payload


def text(value: Any) -> str | None:
    if value is None:
        return None
    # Tararua's feed has lost some punctuation; show the damage instead of guessing the character.
    cleaned = re.sub(r"\s+", " ", re.sub(r"â\?\?", "\N{REPLACEMENT CHARACTER}", str(value))).strip()
    return cleaned or None


def moment(value: Any) -> datetime | None:
    """Dates arrive as epoch milliseconds (UTC) or, from Tararua, as NZ dd/mm/yyyy text."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value / 1000, timezone.utc).astimezone(NZ)
        return datetime.strptime(str(value).strip(), "%d/%m/%Y").replace(tzinfo=NZ)
    except (ValueError, OverflowError, OSError) as exc:
        raise CLIError(f"the council sent a date that could not be read: {value!r}", 6) from exc


def day(value: datetime | None) -> str | None:
    return value.date().isoformat() if value else None


def stamp(value: datetime | None) -> str | None:
    return value.isoformat(timespec="minutes") if value else None


def parse_row(key: str, raw: dict[str, Any]) -> dict[str, Any] | None:
    """One council row as a common record, or None when the council marks it reopened."""
    spec = COUNCILS[key]
    if key == "tararua":
        code, road = text(raw["Road_Statu"]), text(raw["road_name"])
        parts = [f"{int(float(raw[f]))} m" if text(raw[f]) else None for f in ("start_m", "end_m")]
        names = [text(raw["start_name"]), text(raw["end_name"])]
        issue, notes = text(raw["issue"]), text(raw["notes"])
        record = {"council_status": text(raw["Stats_Text"]) or code, "kind": None, "cause": None,
                  "description": issue or notes,
                  "section": " to ".join(p for p in parts if p) or None,
                  "between": " and ".join(n for n in names if n) or None,
                  "starts": None, "expected_end": None, "listed_on": day(moment(raw["added_on"]))}
        # Live, notes can say "Road closed due to slip" from 2023 beside an issue saying it is open to light vehicles.
        if issue and notes and notes != issue:
            record["other_notes"] = notes
        updated = moment(raw["chgd_on"]) or moment(raw["added_on"])
    elif key == "gisborne":
        code, road = text(raw["road_status"]), text(raw["road_id"])
        parts = [text(raw["start_km"]), text(raw["end_km"])]
        record = {"council_status": code, "kind": text(raw["type"]), "cause": text(raw["cause"]),
                  "description": text(raw["description"]),
                  "section": " to ".join(p.lower().replace("km", " km") for p in parts if p) or None, "between": None,
                  "starts": stamp(moment(raw["start_date"])),
                  "expected_end": stamp(moment(raw["expected_resolution"]) or moment(raw["end_date"])),
                  "listed_on": day(moment(raw["added_on"]))}
        # The council's export stops at 93 characters, often mid-sentence.
        if len(str(raw["description"] or "")) >= 93:
            record["description_cut_short"] = True
        updated = moment(raw["update_date"]) or moment(raw["added_on"])
    else:
        if raw["isReopen"] not in (0, 1):
            raise CLIError("Waitaki's reopened marker has changed", 6)
        if raw["isReopen"] == 1:
            return None
        code, road = text(raw["impact"]), text(raw["rdName"])
        record = {"council_status": code, "kind": code, "cause": text(raw["reason"]),
                  "description": text(raw["comments"]), "section": None, "between": None,
                  "starts": stamp(moment(raw["rdClosureAt"])), "expected_end": stamp(moment(raw["exp_resolution"])),
                  "listed_on": None}
        updated = moment(raw["upd_received"])
    if not road:
        raise CLIError(f"{spec['name']} sent a row with no road name", 6)
    age = (now() - updated).days if updated else None
    return {"council": key, "road": road, "category": spec["statuses"].get(code or "", "unknown"),
            "status_code": code, **record, "council_updated_on": day(updated), "days_since_update": age,
            "old_entry": age is None or age > OLD_ROW_DAYS}


def fetch_council(key: str) -> dict[str, Any]:
    spec = COUNCILS[key]
    info = get_json(spec["url"], {})
    names = {field.get("name") for field in info.get("fields") or []}
    missing = sorted(set(spec["fields"]) - names)
    if missing:
        raise CLIError(f"the council's data layout has changed; missing {', '.join(missing)}", 6)
    def last_edit(layer: dict[str, Any]) -> Any:
        return (layer.get("editingInfo") or {}).get("dataLastEditDate")

    edited = last_edit(info)
    if not isinstance(edited, (int, float)):
        raise CLIError("the council's feed no longer states when it was last synced", 6)
    synced = datetime.fromtimestamp(edited / 1000, timezone.utc)
    features: list[dict[str, Any]] = []
    for _page in range(PAGE_LIMIT):
        payload = get_json(spec["url"] + "/query", {
            "where": "1=1", "outFields": ",".join(spec["fields"]), "outSR": 4326, "geometryPrecision": 5,
            "orderByFields": spec["id"], "resultOffset": len(features)})
        page = payload.get("features")
        if not isinstance(page, list):
            raise CLIError("the council's data service returned no list of roads", 6)
        features += page
        if not payload.get("exceededTransferLimit"):
            break
        if not page:
            raise CLIError("the council's list stopped before its end", 6)
    else:
        raise CLIError("the council's list is longer than this tool reads", 6)
    # A list refreshed between two pages can send one road twice, or leave one out with nothing to show for it.
    changed = CLIError("the council's list changed while it was being read; try again", 5)
    if _page:
        now_held = get_json(spec["url"] + "/query", {"where": "1=1", "returnIdsOnly": "true"}).get("objectIds")
        held = [(feature.get("attributes") or {}).get(spec["id"]) for feature in features if isinstance(feature, dict)]
        if not isinstance(now_held, list) or set(now_held) != set(held) or last_edit(get_json(spec["url"], {})) != edited:
            raise changed
    rows, reopened, seen = [], 0, set()
    for feature in features:
        raw = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(raw, dict) or set(spec["fields"]) - set(raw):
            raise CLIError("the council's data service returned a malformed row", 6)
        if raw[spec["id"]] in seen:
            raise changed
        seen.add(raw[spec["id"]])
        try:
            row = parse_row(key, raw)
        except (ValueError, TypeError) as exc:
            raise CLIError("the council's data service returned a value that could not be read", 6) from exc
        if row is None:
            reopened += 1
            continue
        rows.append((row, points(feature.get("geometry"))))
    meta = provenance(spec["url"], spec["name"], licence=spec["licence"],
                      latest_data=synced.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return {"rows": rows, "synced": synced, "meta": meta, "reopened": reopened}


def points(geometry: Any) -> list[list[tuple[float, float]]]:
    """WGS84 lines (a point is a one-vertex line); empty when the council gave no location."""
    if not isinstance(geometry, dict):
        return []
    lines = geometry.get("paths") if "paths" in geometry else [[[geometry.get("x"), geometry.get("y")]]]
    good = []
    for line in lines or []:
        vertices = [(float(p[0]), float(p[1])) for p in line
                    if len(p) >= 2 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p[:2])]
        if vertices:
            good.append(vertices)
    return good


def metres_to(origin: tuple[float, float], lines: list[list[tuple[float, float]]]) -> float:
    """Shortest distance to any segment, on a local flat projection (fine at road scale)."""
    scale = math.cos(math.radians(origin[1]))

    def flat(p: tuple[float, float]) -> tuple[float, float]:
        return ((p[0] - origin[0]) * 111_320 * scale, (p[1] - origin[1]) * 110_950)

    best = math.inf
    for line in lines:
        flats = [flat(p) for p in line]
        for (ax, ay), (bx, by) in zip(flats, flats[1:] or flats):
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = max(0.0, min(1.0, -(ax * dx + ay * dy) / length)) if length else 0.0
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


ABBREVIATIONS = {"rd": "road", "st": "street", "ave": "avenue", "tce": "terrace", "dr": "drive", "ln": "lane",
                 "cres": "crescent", "pl": "place", "hwy": "highway", "ext": "extension"}


def road_words(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value)
    folded = "".join(c for c in folded if not unicodedata.combining(c)).casefold()
    return " ".join(ABBREVIATIONS.get(word, word) for word in re.findall(r"[a-z0-9]+", folded))


def names_road(wanted: str, row: dict[str, Any]) -> str | None:
    """Where an entry names this road: its own "road" field, or only the council's other text. One entry can close several roads."""
    if road_words(wanted) in [road_words(name) for name in (row["road"], *re.split(r"[/,;&()+]|\band\b", row["road"], flags=re.I))]:
        return "road"
    # From the start of a word: "Main Road" is not "Domain Road". It may still be another road: "Murphy Street Extension" is not "Murphy Street".
    if f" {road_words(wanted)}" in f" {road_words(row['road'])}":
        return "longer_road_name"
    for field in ("description", "other_notes", "between", "section"):
        if f" {road_words(wanted)} " in f" {road_words(row.get(field) or '')} ":
            return field
    return None


def council_key(value: str) -> str:
    key = re.sub(r" (district|council)\b", "", road_words(value))
    if key not in COUNCILS:
        raise CLIError(f"{value!r} is not covered. This tool reads only {', '.join(COUNCILS)}; "
                       "check that council's own website. For state highways use nz-road-closures or nzta-highway-info", 2)
    return key


def closures(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if args.road is not None:
        if STATE_HIGHWAY.search(args.road):
            raise CLIError("state highways are not in council lists; use nz-road-closures or nzta-highway-info", 2)
        if not road_words(args.road):
            raise CLIError("--road needs a road name", 2)
    if args.radius is not None and not args.near:
        raise CLIError("--radius needs --near", 2)
    keys = [council_key(args.council)] if args.council else list(COUNCILS)
    coverage, results, warnings, failures = [], [], [], []
    near_unknown = other_status = cut_short = 0
    for key in keys:
        spec = COUNCILS[key]
        try:
            data = fetch_council(key)
        except CLIError as exc:
            if len(keys) == 1:
                raise CLIError(f"{spec['name']}: {exc}", exc.code, retry_after=exc.retry_after) from exc
            failures.append((key, exc))
            coverage.append({"council": key, "checked": False, "problem": str(exc), "source_url": spec["url"]})
            continue
        hours = (now() - data["synced"]).total_seconds() / 3600
        stale = hours > SYNC_STALE_HOURS
        coverage.append({"council": key, "checked": True, "entries": len(data["rows"]), "stale": stale, **data["meta"]})
        if stale:
            warnings.append(f"stale: {spec['name']}'s feed last synced {int(hours // 24)} days ago; recent changes are missing")
        if data["reopened"]:
            warnings.append(f"{data['reopened']} {spec['name']} entries marked reopened are left out")
        for row, lines in data["rows"]:
            if args.road:
                row["road_named_in"] = names_road(args.road, row)
                if not row["road_named_in"]:
                    cut_short += bool(row.get("description_cut_short"))
                    continue
            if args.near:
                if not lines:
                    near_unknown += 1
                    continue
                row["distance_m"] = round(metres_to(args.near, lines))
                if row["distance_m"] > (args.radius or 5000):
                    continue
            if args.status and row["category"] != args.status:
                other_status += 1
                continue
            if lines:
                row["lon"], row["lat"] = lines[0][len(lines[0]) // 2]
            results.append({**row, **data["meta"]})
    if len(failures) == len(keys):
        code = failures[0][1].code if len({exc.code for _key, exc in failures}) == 1 else 5
        raise CLIError("no council could be checked: " + "; ".join(f"{key}: {exc}" for key, exc in failures), code)
    results.sort(key=lambda r: r.get("distance_m", 0))
    checked = [COUNCILS[c["council"]]["name"] for c in coverage if c["checked"]]
    if failures:
        warnings.insert(0, "partial: could not check " + ", ".join(COUNCILS[key]["name"] for key, _exc in failures))
    if not results:
        warnings.insert(0, f"No matching entry in the lists of {', '.join(checked)}. {NOT_LISTED}")
    else:
        warnings.append(f"Checked only {', '.join(checked)}. A road that is not listed is not confirmed open.")
    if longer := sorted({row["road"] for row in results if row.get("road_named_in") == "longer_road_name"}):
        warnings.insert(bool(failures), f"not an exact match: {args.road!r} is only part of the listed name {'; '.join(longer)}, which may be a different road. Check which road is meant.")
    if any(row.get("road_named_in", "road") not in ("road", "longer_road_name") for row in results):
        warnings.append("some entries are filed under another road and only mention this name (see road_named_in), perhaps within a longer name; read the description to see which roads are affected")
    if cut_short:
        warnings.append(f"{cut_short} other entries have a description the council cut short, so a road named only in the missing part would not be found")
    if other_status:
        warnings.append(f"{other_status} entries match but have another status; run again without --status to see them")
    if near_unknown:
        warnings.append(f"{near_unknown} entries have no location and could not be measured")
    if any(row["category"] == "unknown" for row in results):
        warnings.append("some entries have a status this tool does not know; read council_status and description")
    if any(row["category"] == "planned" for row in results):
        warnings.append("planned closures may be lifted for some dates; read the description")
    if any(row.get("other_notes") for row in results):
        warnings.append("other_notes is a second text the council keeps for the entry. It can be from an earlier stage and contradict the status; go by council_status and description")
    if any(row["old_entry"] for row in results):
        warnings.append(f"old_entry marks rows the council has not updated for over {OLD_ROW_DAYS} days, or never dated")
    single = coverage[0] if len(keys) == 1 else None
    meta: dict[str, Any] = dict(data["meta"]) if single else provenance(SOURCE_URL, PUBLISHER)
    meta.update(coverage=coverage, partial=bool(failures) or any(c.get("stale") for c in coverage),
                not_covered="every other council, and all state highways", total=len(results), warnings=warnings)
    return results, meta


def sources(_args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = [{"council": key, "name": spec["name"], "source_url": spec["url"], "licence": spec["licence"],
             "item_page": f"https://www.arcgis.com/home/item.html?id={spec['item']}",
             "status_meanings": spec["statuses"]} for key, spec in COUNCILS.items()]
    return rows, {**provenance(SOURCE_URL, PUBLISHER), "not_covered": "every other council, and all state highways",
                  "warnings": ["this list is built in; run closures for live data"]}


def near_arg(value: str) -> tuple[float, float]:
    try:
        lon, lat = (float(part) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--near must be lon,lat") from exc
    if not (160 <= lon <= 180 and -50 <= lat <= -30):
        raise argparse.ArgumentTypeError("--near must be longitude,latitude in New Zealand, such as 178.0,-38.6")
    return lon, lat


def radius_arg(value: str) -> float:
    try:
        metres = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--radius must be metres") from exc
    if not 1 <= metres <= 100_000:
        raise argparse.ArgumentTypeError("--radius must be 1 to 100000 metres")
    return metres


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("closures", help="closures and restrictions the councils list now")
    command.add_argument("--council", help="tararua, gisborne or waitaki (default: all three)")
    command.add_argument("--road", help="part of a road name; also finds entries that mention the road in their description")
    command.add_argument("--status", choices=CATEGORIES, help="one category only")
    command.add_argument("--near", type=near_arg, metavar="LON,LAT", help="entries near a point (WGS84)")
    command.add_argument("--radius", type=radius_arg, metavar="METRES", help="distance for --near (default 5000)")
    command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    command = sub.add_parser("sources", help="councils covered, with licences and status meanings")
    command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def human(rows: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    for row in rows:
        if "road" not in row:
            print(f"{row['name']}: {row['licence']}, {row['item_page']}")
            continue
        where = f" ({row['section']})" if row["section"] else ""
        print(f"{row['road']}{where}, {row['publisher']}: {row['council_status']} [{row['category']}]")
        if row["between"]:
            print(f"  between {row['between']}")
        if row["description"]:
            print(f"  {row['description']}{'...' if row.get('description_cut_short') else ''}")
        if row.get("other_notes"):
            print(f"  council's other notes, which may be from an earlier stage: {row['other_notes']}")
        dates = [f"{label} {row[key]}" for label, key in (("from", "starts"), ("expected to end", "expected_end"),
                                                         ("council updated", "council_updated_on")) if row[key]]
        print("  " + "; ".join(dates + (["old entry"] if row["old_entry"] else [])))
    for entry in meta.get("coverage", []):
        state = f"{entry['entries']} entries, synced {entry['latest_data']}" if entry["checked"] else f"NOT CHECKED: {entry['problem']}"
        print(f"{entry['council']}: {state} {entry['source_url']}")
    for warning in meta.get("warnings", []):
        print(f"Note: {warning}")
    print(f"Not covered: {meta['not_covered']}. Retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        rows, meta = {"closures": closures, "sources": sources}[args.command](args)
    except CLIError as exc:
        if "--json" in argv:
            print(json.dumps(error_envelope(exc.code, str(exc), provenance(SOURCE_URL, PUBLISHER), retry_after=exc.retry_after),
                             indent=2, ensure_ascii=False))
        else:
            print(f"nz-local-road-closures: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
    else:
        human(rows, meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
