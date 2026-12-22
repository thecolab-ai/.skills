#!/usr/bin/env python3
"""Show what published New Zealand hazard maps say at one point, layer by layer."""
from __future__ import annotations

import argparse
import functools
import json
import math
import pathlib
import sys
import unicodedata
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable

import layers as registry
from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402

MAPPED = "mapped here"
NOT_MAPPED = "not mapped here"
NO_MAP = "no map found"

PUBLISHER = "NEMA, GNS Science and New Zealand councils (named on each result)"
LICENCE = "Differs by layer; see `licence` on each result"
NOTICE = (
    f'Each result is about one map. "{MAPPED}" can be a low category, so read the entry. "{NOT_MAPPED}" means that map covers the '
    f'point and shows nothing there. "{NO_MAP}" means this skill cannot say either way. None of these says a place is safe. '
    "Councils hold more maps than this skill checks; ask the council or get a LIM report before relying on it."
)
NOT_STATED = "not stated by the publisher"
SOURCE_HOSTS = sorted({urllib.parse.urlparse(url).hostname for url in (
    registry.TSUNAMI, registry.GNS, registry.REGIONS, *(row["url"] for row in registry.LAYERS))})
TRACE_METRES = 1000
EVACUATION_ZONES = {"Red", "Orange", "Yellow", "Purple", "Blue Inundation", "Between Inundation and Safe"}
OUTSIDE_ZONES = {"Inland", "Outside Inland", "Safe"}


# Requests each host left unanswered during this run. Two mean a dead server; one can be a single slow map.
_unanswered: Counter[str] = Counter()
DEAD_AFTER = 2


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None, *, meta: dict[str, Any] | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, nzfetch.wait_with(code, retry_after)
        self.meta = meta or {}


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def cites_url(read):
    """Make any failure name the layer that was really asked for: the function's first argument."""
    @functools.wraps(read)
    def wrapped(url: str, *args: Any, **kwargs: Any):
        try:
            return read(url, *args, **kwargs)
        except SkillError as exc:
            exc.meta.setdefault("source_url", url)
            raise
    return wrapped


def fetch(url: str, **params: Any) -> tuple[dict[str, Any], str]:
    full = f"{url}?{urllib.parse.urlencode({**params, 'f': 'json'})}"
    host = urllib.parse.urlparse(url).hostname or ""
    if _unanswered[host] >= DEAD_AFTER:
        raise SkillError(5, f"network error: skipped, {host} did not answer earlier in this check", nzfetch.NO_WAIT, meta={"requested": False})
    try:
        data = nzfetch.fetch_json(full, timeout=25, allowed_hosts=SOURCE_HOSTS)
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate_limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        if exc.no_answer:  # an error or an unusable reply is about one layer; the server's other maps may still work
            _unanswered[host] += 1
        raise SkillError(5, f"network error: {exc}", exc.retry_after) from exc
    if not isinstance(data, dict):
        raise SkillError(6, "map service did not return an object")
    if data.get("error"):
        raise SkillError(5, f"map service error: {str(data['error'])[:200]}")
    return data, full


@cites_url
def at_point(url: str, point: tuple[float, float], fields: list[str], metres: int = 0) -> tuple[list[dict[str, Any]], str]:
    """Attributes of every feature at the point, limited to the named fields."""
    params: dict[str, Any] = {"where": "1=1", "geometry": f"{point[1]},{point[0]}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                              "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(fields), "returnGeometry": "false"}
    if metres:
        params.update(distance=metres, units="esriSRUnit_Meter")
    data, full = fetch(f"{url}/query", **params)
    if not isinstance(data.get("features"), list) or data.get("exceededTransferLimit"):
        raise SkillError(6, "map service returned a partial or unexpected answer")
    rows = []
    for feature in data["features"]:
        row = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or any(name not in row for name in fields):
            raise SkillError(6, "map entry is missing expected fields; the layer has changed")
        rows.append({name: row[name] for name in fields})
    return rows, full


@cites_url
def layer_date(url: str, expect: str) -> str | None:
    """Confirm the layer is still the one we checked, and return its last data edit."""
    data, _ = fetch(url)
    if (data.get("name") or "").strip() != expect:
        raise SkillError(6, f"layer is now called {data.get('name')!r}, expected {expect!r}")
    edited = (data.get("editingInfo") or {}).get("dataLastEditDate")
    return f"{day(edited)} (last edit of the layer's data)" if edited else None


def day(epoch_ms: Any) -> str:
    return datetime.fromtimestamp(epoch_ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def clean(row: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """Rename source fields, drop blanks, and turn epoch dates into days."""
    entry = {}
    for field, name in names.items():
        value = row[field]
        if isinstance(value, str):
            value = " ".join(value.split())
        elif isinstance(value, (int, float)) and value > 10**11:
            value = day(value)
        if value not in (None, ""):
            entry[name] = value
    return entry


def result(hazard: str, layer: str | None, status: str, reason: str, **details: Any) -> dict[str, Any]:
    return {"hazard": hazard, "layer": layer, "result": status, "reason": reason, "entries": [], **details}


def check_council_layer(row: dict[str, Any], point: tuple[float, float]) -> dict[str, Any]:
    date = layer_date(row["url"], row["expect"])
    found, source_url = at_point(row["url"], point, list(row["fields"]))
    entries = [clean(item, row["fields"]) for item in found]
    if entries:
        status, reason = MAPPED, f"{len(entries)} map entr{'y' if len(entries) == 1 else 'ies'} at this point"
    else:
        status, reason = NO_MAP, ("the map shows nothing at this point, but its publisher does not say which areas it covers, "
                                  "so the point may never have been assessed")
        kind, *rest = row["covers"] or (None,)
        if kind == "region":
            status, reason = NOT_MAPPED, rest[0]
        elif kind:
            if coverage_hit(rest[0], point) == (kind == "inside"):
                status, reason = NOT_MAPPED, rest[1]
            else:
                reason = "the publisher has not modelled this point"
    return result(row["hazard"], row["layer"], status, reason, entries=entries, publisher=row["publisher"], source_url=source_url,
                  layer_url=row["url"], date=row["date"] or date or NOT_STATED, licence=row["licence"],
                  **({"caveat": row["caveat"]} if row["caveat"] else {}))


@cites_url
def coverage_hit(url: str, point: tuple[float, float]) -> bool:
    data, _ = fetch(f"{url}/query", where="1=1", geometry=f"{point[1]},{point[0]}", geometryType="esriGeometryPoint", inSR=4326,
                    spatialRel="esriSpatialRelIntersects", returnCountOnly="true")
    if not isinstance(data.get("count"), int):
        raise SkillError(6, "coverage layer returned no count")
    return data["count"] > 0


def check_tsunami(point: tuple[float, float]) -> dict[str, Any]:
    date = layer_date(registry.TSUNAMI, "Aotearoa_Tsunami_Evacuation_Zones")
    rows, source_url = at_point(registry.TSUNAMI, point, ["Zones", "E_Action", "Region", "Source", "DrawOrder"])
    # Zones overlap. DrawOrder puts the most exposed zone first.
    rows.sort(key=lambda row: row["DrawOrder"] if isinstance(row["DrawOrder"], (int, float)) else 99)
    kinds = set()
    entries = []
    names = {"Zones": "zone", "E_Action": "text", "Region": "region"}
    for row in rows:
        text = " ".join((row["E_Action"] or "").split())
        if "not yet defined" in text:
            kinds.add("undefined")
        elif row["Zones"] in EVACUATION_ZONES:
            kinds.add("zone")
        elif row["Zones"] in OUTSIDE_ZONES:
            kinds.add("outside")
        elif row["Zones"] == "Marine":
            kinds.add("offshore")
        else:
            raise SkillError(6, f"unrecognised tsunami zone {row['Zones']!r}")
        entries.append((clean(row, names), row["Zones"] in EVACUATION_ZONES))
    if "zone" in kinds:
        status, reason = MAPPED, "inside a tsunami evacuation zone"
        # An overlapping "you do not need to evacuate" entry would contradict the zone.
        others = [entry["zone"] for entry, is_zone in entries if not is_zone]
        entries = [item for item in entries if item[1]]
        if others:
            reason += f"; the map also has overlapping entries here ({', '.join(others)}), left out because the evacuation zone takes priority"
    elif "undefined" in kinds:
        status, reason = NO_MAP, "the map says evacuation zones are not yet defined for some or all of this area"
    elif "outside" in kinds:
        status, reason = NOT_MAPPED, "the map covers this point and puts it outside the evacuation zones"
    elif "offshore" in kinds:
        status, reason = NO_MAP, "the map marks this point as offshore; evacuation zones are for land"
    else:
        status, reason = NO_MAP, "the national map has no entry at this point"
    sources = sorted({" ".join(row["Source"].split()) for row in rows if row["Source"] and row["Source"] != "not yet defined"})
    return result("tsunami", "Tsunami evacuation zones (national)", status, reason, entries=[entry for entry, _ in entries],
                  publisher="National Emergency Management Agency", source_url=source_url, layer_url=registry.TSUNAMI, date=date or NOT_STATED,
                  licence="; ".join([registry.NEMA_LICENCE, *(f"zone source: {name}" for name in sources)]),
                  caveat="Zone colours and what they mean differ between regions. This is not a live tsunami warning.")


def ask_once(read: Callable[[], Any]) -> Callable[[], Any]:
    """Remember the answer, or the failure, so maps that share a request don't repeat it."""
    known: list[tuple[Any, SkillError | None]] = []

    def answer() -> Any:
        if not known:
            try:
                known.append((read(), None))
            except SkillError as exc:
                known.append((None, exc))
        value, exc = known[0]
        if exc:
            # Its own wait, not that of the maps read since.
            raise SkillError(exc.code, str(exc), exc.retry_after or nzfetch.NO_WAIT, meta=dict(exc.meta)) from exc
        return value
    return answer


def fault_coverage(point: tuple[float, float]) -> set[str]:
    """How far GNS has mapped here: "High-res available", "No high-res data yet" (land) or "No data coming" (sea)."""
    labels = {row["label"] for row in at_point(registry.FAULT_COVERAGE, point, ["label"])[0]}
    if labels - {"High-res available", "No high-res data yet", "No data coming"}:
        raise SkillError(6, f"unrecognised fault coverage label {sorted(labels)}", meta={"source_url": registry.FAULT_COVERAGE})
    return labels


FAULT_BASE = {"publisher": "GNS Science (Earth Sciences New Zealand)", "date": f"{NOT_STATED}; updated from time to time without notice",
              "licence": registry.GNS_LICENCE}
TRACES_LAYER = "Active fault traces within 1 km (national, 1:250,000)"
# (layer name, url, the layer's own name, what an entry is, its extra field)
FAULT_ZONES = (("Fault avoidance zones (high resolution)", registry.FAULT_AVOIDANCE, "Fault Avoidance Zones", "fault avoidance zone", "fault_complexity"),
               ("Fault awareness areas (high resolution)", registry.FAULT_AWARENESS, "Fault Awareness Areas", "fault awareness area", "certainty"))


# Coverage is only asked for when a map is empty: a mapped fault is an answer without it.
def check_fault_traces(point: tuple[float, float], coverage: Callable[[], set[str]]) -> dict[str, Any]:
    layer_date(registry.FAULT_TRACES, "1:250 000 Active Faults")
    names = {"name": "fault", "acc": "position_accuracy", "slip_type": "movement", "slip_rate": "slip_rate",
             "rec_interval": "recurrence_interval_class", "last_event": "last_event"}
    rows, source_url = at_point(registry.FAULT_TRACES, point, list(names), TRACE_METRES)
    if rows:
        status, reason = MAPPED, f"{len(rows)} mapped trace section(s) within {TRACE_METRES // 1000} km of the point"
    elif coverage() & {"High-res available", "No high-res data yet"}:
        status, reason = NOT_MAPPED, "the national map covers the mainland and shows no trace within 1 km"
    else:
        status, reason = NO_MAP, "the national fault map does not cover this point"
    entries: list[dict[str, Any]] = []
    for entry in (clean(row, names) for row in rows):
        if entry not in entries:
            entries.append(entry)
    return result("fault", TRACES_LAYER, status, reason, entries=entries, source_url=source_url, layer_url=registry.FAULT_TRACES, **FAULT_BASE,
                  caveat="Too coarse for one property: GNS says not to use it at a finer scale than 1:100,000. Unmapped faults exist.")


def check_fault_zones(point: tuple[float, float], coverage: Callable[[], set[str]], zone: tuple[str, ...]) -> dict[str, Any]:
    layer, url, expect, kind, extra = zone
    layer_date(url, expect)
    names = {"fault_name": "fault", extra: extra, "ri_class": "recurrence_interval_class", "report": "report", "councilsitelink": "report_link"}
    rows, source_url = at_point(url, point, list(names))
    if rows:
        status, reason = MAPPED, f"{kind} at this point"
    elif "High-res available" in coverage():
        status, reason = NOT_MAPPED, f"GNS marks this area as having high-resolution fault mapping, and it shows no {kind} here"
    else:
        status, reason = NO_MAP, "GNS has no high-resolution fault mapping for this area yet"
    return result("fault", layer, status, reason, entries=[{"zone": kind, **clean(row, names)} for row in rows], source_url=source_url,
                  layer_url=url, **FAULT_BASE, caveat="Council terms may also apply to the reports.")


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def locate(point: tuple[float, float]) -> list[tuple[str | None, SkillError | None]]:
    """Region and district, each as (name, why it is unknown). Both are None outside every council area."""
    found: list[tuple[str | None, SkillError | None]] = []
    for url, field in ((registry.REGIONS, "REGC2025_V1_00_NAME"), (registry.DISTRICTS, "TA2025_V1_00_NAME")):
        try:
            rows, _ = at_point(url, point, [field])
        except SkillError as exc:
            found.append((None, exc))
            continue
        name = rows[0][field] if rows else None
        found.append((None if not name or name.startswith("Area Outside") else name.removesuffix(" Region"), None))
    return found


def cmd_at(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    point = (args.lat, args.lon)
    hazards = [args.hazard] if args.hazard else list(registry.HAZARDS)
    (region, no_region), (district, no_district) = locate(point)
    checks: list[tuple[str, str, str, Any]] = []
    if "tsunami" in hazards:
        checks.append(("tsunami", "Tsunami evacuation zones (national)", registry.TSUNAMI, lambda: check_tsunami(point)))
    if "fault" in hazards:
        coverage = ask_once(lambda: fault_coverage(point))
        checks.append(("fault", TRACES_LAYER, registry.FAULT_TRACES, lambda: check_fault_traces(point, coverage)))
        checks += [("fault", zone[0], zone[1], lambda zone=zone: check_fault_zones(point, coverage, zone)) for zone in FAULT_ZONES]
    unplaced: dict[str, SkillError] = {}  # hazards with council maps that may apply, but the council is not known
    for row in registry.LAYERS:
        if row["hazard"] not in hazards or not (no_region or row["region"] == region):
            continue
        unknown = no_region or (no_district if row["districts"] else None)
        if unknown:
            unplaced.setdefault(row["hazard"], unknown)
        elif not row["districts"] or district in row["districts"]:
            checks.append((row["hazard"], row["layer"], row["url"], lambda row=row: check_council_layer(row, point)))
    results, failures, details = [], [], {}
    # The national maps need no council, so a failed council lookup is only a gap in the council maps.
    for hazard, exc in unplaced.items():
        gap = SkillError(exc.code, f"could not work out which council area this is: {exc}", exc.retry_after or nzfetch.NO_WAIT, meta=dict(exc.meta))
        failures.append((f"Council {hazard} maps", gap))
        details[gap] = {"hazard": hazard, "layer": f"Council {hazard} maps", "layer_url": None, **gap.meta, **describe(gap)}
    for hazard, name, url, check in checks:
        try:
            results.append(check())
        except SkillError as exc:
            failures.append((name, exc))
            # layer_url is the map; source_url is the request that failed, which can be a coverage layer.
            details[exc] = {"hazard": hazard, "layer": name, "layer_url": url, "source_url": url, **exc.meta, **describe(exc)}
    failed = [details[exc] for _, exc in ranked(failures)]
    lookups = [{**exc.meta, **describe(exc)} for exc in (no_region, no_district) if exc]
    lookup_failed = {"council_lookup_failed": lookups} if lookups else {}
    # A lookup that is not already named as the reason for a gap. Running the command again repeats it, so its wait counts too.
    others = [(f"Council {kind} lookup", exc) for kind, exc in (("region", no_region), ("district", no_district)) if exc and exc not in unplaced.values()]
    if failed and not results:
        code, message, retry_after = combine(failures + others)
        # A skipped map always follows one that was asked.
        url = next(exc.meta.get("source_url") or details[exc]["source_url"] for _, exc in ranked(failures + others) if exc.meta.get("requested", True))
        raise SkillError(code, f"every map failed: {message}", retry_after or nzfetch.NO_WAIT, meta={"source_url": url, "could_not_check": failed, **lookup_failed})
    place = " / ".join(filter(None, [district, region])) or ("council area not known" if no_region or no_district else "outside every council area")
    for hazard in hazards:
        if hazard not in {name for name, *_ in checks} and hazard not in unplaced:
            results.append(result(hazard, None, NO_MAP, f"this skill has no {hazard} map for {place}; the council may have one"))
    results.sort(key=lambda row: hazards.index(row["hazard"]))
    meta = {"source_url": registry.REGIONS, "latitude": args.lat, "longitude": args.lon, "region": region, "district": district,
            "partial": bool(failed), "could_not_check": failed, "notice": NOTICE, **lookup_failed}
    lines = [f"Hazard maps at {args.lat}, {args.lon} ({place})"]
    for row in results:
        lines += ["", f"{row['hazard'].upper()}: {row['layer'] or 'no layer'}", f"  {row['result']}: {row['reason']}"]
        lines += ["  - " + "; ".join(f"{key}: {value}" for key, value in entry.items()) for entry in row["entries"][:5]]
        if len(row["entries"]) > 5:
            lines.append(f"  - and {len(row['entries']) - 5} more entries (use --json)")
        if row["layer"]:
            lines += [f"  Source: {row['publisher']}, {row['layer_url']}", f"  Date: {row['date']}", f"  Licence: {row['licence']}"]
        if row.get("caveat"):
            lines.append(f"  Note: {row['caveat']}")
    if failed:
        lines += ["", "PARTIAL ANSWER. These maps could not be checked:", *(f"  - {f['hazard']}: {f['layer']}: {with_wait(f)}" for f in failed)]
    if others:
        lines += ["", *(f"{name} failed: {with_wait(describe(exc))}" for name, exc in others)]
    return results, meta, [*lines, "", NOTICE]


def cmd_layers(args: argparse.Namespace) -> tuple[list[Any], dict[str, Any], list[str]]:
    national = [
        {"hazard": "tsunami", "region": "New Zealand", "layer": "Tsunami evacuation zones (national)", "publisher": "National Emergency Management Agency",
         "layer_url": registry.TSUNAMI, "licence": registry.NEMA_LICENCE, "can_show_not_mapped": True},
        {"hazard": "fault", "region": "New Zealand", "layer": TRACES_LAYER, "publisher": "GNS Science",
         "layer_url": registry.FAULT_TRACES, "licence": registry.GNS_LICENCE, "can_show_not_mapped": True},
        *({"hazard": "fault", "region": "New Zealand", "layer": name, "publisher": "GNS Science", "layer_url": url,
           "licence": registry.GNS_LICENCE, "can_show_not_mapped": True} for name, url, *_ in FAULT_ZONES),
    ]
    council = [{"hazard": row["hazard"], "region": row["region"], "layer": row["layer"], "publisher": row["publisher"], "layer_url": row["url"],
                "licence": row["licence"], "can_show_not_mapped": bool(row["covers"]),
                **({"districts": list(row["districts"])} if row["districts"] else {})} for row in registry.LAYERS]
    rows = national + council
    if args.region:
        regions = sorted({row["region"] for row in council})
        if fold(args.region) not in map(fold, regions):
            raise SkillError(2, f"no council maps for {args.region!r}. Regions with at least one: {', '.join(regions)}. "
                                "The national tsunami and fault maps still apply")
        rows = national + [row for row in council if fold(row["region"]) == fold(args.region)]
    if args.hazard:
        rows = [row for row in rows if row["hazard"] == args.hazard]
    meta = {"source_url": registry.REGIONS, "count": len(rows), "list_checked": "2026-12-22",
            "note": "This is the skill's own list of maps, last checked on list_checked. It is not every map councils publish."}
    lines = [f"{len(rows)} hazard maps"]
    lines += [f"- {row['region']}: {row['hazard']}: {row['layer']} ({row['publisher']}). {row['licence']}" for row in rows]
    return rows, meta, [*lines, meta["note"]]


def coordinate(raw: str, name: str, ranges: tuple[tuple[float, float], ...]) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{name} must be a number") from exc
    if not math.isfinite(value) or not any(low <= value <= high for low, high in ranges):
        raise argparse.ArgumentTypeError(f"{name} is not in New Zealand")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="What published NZ hazard maps show at a point (read-only)")
    sub = parser.add_subparsers(dest="command", required=True)
    at = sub.add_parser("at", help="check every map this skill knows at one point")
    at.add_argument("--lat", type=lambda raw: coordinate(raw, "latitude", ((-53, -29),)), required=True, help="WGS84 latitude")
    at.add_argument("--lon", type=lambda raw: coordinate(raw, "longitude", ((165, 180), (-179.9, -175))), required=True, help="WGS84 longitude")
    at.set_defaults(func=cmd_at)
    listing = sub.add_parser("layers", help="list the maps this skill checks")
    listing.add_argument("--region", help="council region, for example Otago")
    listing.set_defaults(func=cmd_layers)
    for command in (at, listing):
        command.add_argument("--hazard", choices=registry.HAZARDS)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _unanswered.clear()
    try:
        args = cli_args.parse(build_parser(), argv)
        results, details, lines = args.func(args)
    except SkillError as exc:
        if "--json" in argv:
            meta = {**provenance(registry.TSUNAMI, PUBLISHER, licence=LICENCE), **exc.meta}
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-hazard-layers: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.code
    meta = {**provenance(details.pop("source_url"), PUBLISHER, licence=LICENCE), **details}
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
    else:
        print("\n".join([*lines, f"Retrieved {meta['retrieved_at']} (UTC)."]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
