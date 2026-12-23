#!/usr/bin/env python3
"""List consented water takes and published water allocation near a point."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

import layers  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

NZ = ZoneInfo("Pacific/Auckland")
TIMEOUT = 40
PAGE = 1000
MAX_POINTS = 5000
ALLOCATION_WARNING = "Published allocation figures are indicative. 'Remaining' is not a right to take water. Ask the council before relying on it."


class BadRequest(Exception):
    pass


class SourceChanged(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BadRequest(message)


# --- reading a layer ------------------------------------------------------

def fetch(url: str, params: dict) -> dict:
    full = f"{url}?{urllib.parse.urlencode(params | {'f': 'json'})}"
    payload = nzfetch.fetch_json(full, timeout=TIMEOUT, allowed_hosts={urllib.parse.urlparse(url).hostname})
    if not isinstance(payload, dict):
        raise SourceChanged("map service reply is not an object")
    if "error" in payload:
        code = (payload["error"] or {}).get("code") if isinstance(payload["error"], dict) else None
        raise SourceChanged(f"map service returned an error (code {code})")
    return payload


def layer_info(layer: dict, fields: list[str]) -> tuple[str, dict]:
    """Check every field still exists, and read when the council last edited the layer."""
    info = fetch(layer["url"], {})
    present = {f.get("name") for f in info.get("fields") or []}
    missing = sorted(set(fields) - present)
    if missing:
        raise SourceChanged(f"map layer no longer has: {', '.join(missing)}")
    oid = next((f["name"] for f in info["fields"] if f.get("type") == "esriFieldTypeOID"), None)
    if not oid:
        raise SourceChanged("map layer has no row number")
    edited = (info.get("editingInfo") or {}).get("dataLastEditDate") or (info.get("editingInfo") or {}).get("lastEditDate")
    stamp = datetime.fromtimestamp(edited / 1000, timezone.utc) if isinstance(edited, (int, float)) else None
    state = {"source_url": layer["url"], "data_updated": stamp.astimezone(NZ).isoformat(timespec="minutes") if stamp else None, "warnings": []}
    if stamp is None:
        state["warnings"].append("The council's layer does not say when it was last updated.")
    elif layer["max_age_days"] and datetime.now(timezone.utc) - stamp > timedelta(days=layer["max_age_days"]):
        state["warnings"].append(f"STALE: this layer was last updated on {stamp.astimezone(NZ).date().isoformat()}, longer ago than expected.")
    return oid, state


def layer_warnings(states: list[dict]) -> list[str]:
    return list(dict.fromkeys(w for state in states for w in state["warnings"]))


def near_query(where: str, lat: float, lon: float, km: float | None) -> dict:
    query = {"where": where, "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}
    if km is not None:
        query |= {"distance": km * 1000, "units": "esriSRUnit_Meter"}
    return query


def read_rows(layer: dict, oid: str, fields: list[str], query: dict, geometry: bool) -> list[tuple[dict, dict]]:
    """Every matching row, or an error. Rows carry only the requested fields."""
    total = fetch(f"{layer['url']}/query", query | {"returnCountOnly": "true"}).get("count")
    if not isinstance(total, int):
        raise SourceChanged("map service did not return a count")
    if total > MAX_POINTS:
        raise BadRequest(f"{total} points match, more than this skill reads at once ({MAX_POINTS}). Use a smaller --km.")
    rows, seen = [], set()
    while len(rows) < total:
        page = fetch(f"{layer['url']}/query", query | {
            "outFields": ",".join([oid, *fields]), "returnGeometry": str(geometry).lower(), "outSR": 4326,
            "orderByFields": oid, "resultOffset": len(rows), "resultRecordCount": PAGE,
        }).get("features")
        if not isinstance(page, list):
            raise SourceChanged("map service reply has no features")
        if not page:
            break
        for feature in page:
            attributes = feature.get("attributes") or {}
            if not set(fields) <= set(attributes) or attributes.get(oid) in seen:
                raise SourceChanged("map service repeated or left out data")
            seen.add(attributes.get(oid))
            rows.append(({f: attributes[f] for f in fields}, feature.get("geometry") or {}))
    if len(rows) != total:
        raise SourceChanged(f"map service returned {len(rows)} of {total} rows, so the answer would be incomplete")
    return rows


# --- which council a place belongs to -------------------------------------

def regions_in_range(lat: float, lon: float, km: float | None) -> dict[str, str]:
    """Code and name of every council region the point or circle touches."""
    code, name = "REGC2025_V1_00", "REGC2025_V1_00_NAME"
    reply = fetch(f"{layers.REGIONS}/query", near_query("1=1", lat, lon, km) | {"outFields": f"{code},{name}", "returnGeometry": "false"})
    if not isinstance(reply.get("features"), list) or reply.get("exceededTransferLimit"):
        raise SourceChanged("the region boundary reply is incomplete")
    found = {}
    for feature in reply["features"]:
        row = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in (code, name)):
            raise SourceChanged("the region boundary reply has no region names")
        if not row[name].startswith("Area Outside"):
            found[row[code]] = row[name]
    return found


def check_region(council: str, lat: float, lon: float, km: float | None) -> tuple[list[str] | None, list[str]]:
    """Refuse a place outside the council's region, and name the other regions a search circle reaches.

    A council's map is empty outside its region, which would read as 'no takes here'.
    """
    publisher = layers.COUNCILS[council]["publisher"]
    try:
        found = regions_in_range(lat, lon, km)
    except (nzfetch.FetchError, SourceChanged):
        return None, [f"INCOMPLETE: could not check which council region this place is in. {publisher}'s map only covers its own region, so an empty answer may mean the place is outside it."]
    names = sorted(found.values())
    ours = layers.REGION_CODES[council]
    keys = {code: key for key, code in layers.REGION_CODES.items()}
    others = [f"{name} (--council {keys[code]})" if code in keys else f"{name} (not covered by this skill)" for code, name in sorted(found.items()) if code != ours]
    if ours not in found:
        where = f"It is in: {', '.join(others)}" if others else "It is not in any council's region"
        raise BadRequest(f"that {'place' if km is None else 'search area'} is outside the {council} region, so {publisher}'s map says nothing about it. {where}. Check --lat, --lon and --council.")
    if others:
        return names, [f"INCOMPLETE: the search area also reaches {', '.join(others)}. Only {publisher}'s part is shown."]
    return names, []


# --- cleaning values ------------------------------------------------------

def number(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def day(value) -> str | None:
    """Layers store dates as either UTC midnight or New Zealand midnight."""
    stamp = number(value)
    if stamp is None:
        return None
    try:
        when = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return (when if stamp % 86_400_000 == 0 else when.astimezone(NZ)).date().isoformat()


def reviewed(value, allowed, left_out: list) -> str | None:
    """Pass on text only when it is on a reviewed list. Anything else could be a name."""
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    if text in allowed:
        return allowed[text] if isinstance(allowed, dict) else text
    left_out.append(1)
    return None


def amount(value, unit: str, factor: float | None, common_unit: str, *, may_be_negative: bool = False) -> dict | None:
    published = number(value)
    if published is None:
        return None
    result = {"published": published, "published_unit": unit, "common": None, "common_unit": common_unit}
    if published < 0 and not may_be_negative:
        result["note"] = "Negative as published, so it is not converted."
    elif factor is not None:
        result["common"] = round(published * factor, 4)
    return result


def distance_km(lat: float, lon: float, geometry: dict) -> float | None:
    """Kilometres to the nearest part of a point, multipoint or line."""
    scale = math.cos(math.radians(lat))
    flat = lambda p: ((p[0] - lon) * 111.32 * scale, (p[1] - lat) * 110.95)  # noqa: E731
    if "x" in geometry and "y" in geometry:
        parts = [[(geometry["x"], geometry["y"])]]
    elif geometry.get("points"):
        parts = [[p] for p in geometry["points"]]
    else:
        parts = geometry.get("paths") or []
    best = None
    for part in parts:
        points = [flat(p) for p in part if number(p[0]) is not None and number(p[1]) is not None]
        for (ax, ay), (bx, by) in zip(points, points[1:] or points):
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = max(0.0, min(1.0, -(ax * dx + ay * dy) / length)) if length else 0.0
            gap = math.hypot(ax + t * dx, ay + t * dy)
            best = gap if best is None else min(best, gap)
    return best


# --- takes ----------------------------------------------------------------

def make_take(council: str, layer: dict, row: dict, distance: float | None, left_out: list) -> dict:
    notes = []
    take_type = reviewed(row[layer["type"]], layers.TAKE_TYPES, left_out)
    uses = [reviewed(row[f], layers.WATER_USES, left_out) for f in layer["uses"]]
    uses += [label for field, label in layer.get("flags", {}).items() if row[field] == "CHECKED"]
    field, unit, factor = layer["rate"]
    rate = amount(row[field], unit, factor, "l/s")
    if rate and take_type == "groundwater" and (rate["common"] or 0) > 5000:
        rate["common"] = None
        rate["note"] = "Not a believable rate for a bore, so it is not converted. Check the consent."
    volumes = []
    for kind, field, unit, factor in layer["volumes"]:
        if kind == "per_period":
            days = number(row[layer["period_days"]])
            good = days is not None and 1 <= days <= 366
            item = amount(row[field], f"m3 per {days:g} days" if good else "m3, period not stated", 1 / days if good else None, "m3/day (average over the period)")
        else:
            item = amount(row[field], unit, factor, unit)
        if item:
            volumes.append({"kind": kind} | item)
    for item in [rate, *volumes]:
        if item and item["published"] == 0:
            item["common"] = None
            item["note"] = "Published as 0, which may mean the figure was not recorded."
    if rate is None:
        notes.append("No rate is published for this take.")
    area = number(row[layer["area_ha"]]) if layer["area_ha"] else None
    expires = day(row[layer["expires"]]) if layer["expires"] else None
    return {
        "council": council,
        "distance_km": round(distance, 2) if distance is not None else None,
        "take_type": take_type,
        "water_body": reviewed(row[layer["water_body"]], layers.BOP_WATER_BODIES, left_out) if layer.get("water_body") else None,
        "management_area": reviewed(row[layer["area_name"]], layers.BOP_AREAS, left_out) if layer.get("area_name") else None,
        "status": reviewed(row[layer["status"]], layers.STATUSES, left_out) if layer["status"] else None,
        "uses": [u for i, u in enumerate(uses) if u and u not in uses[:i]],
        "irrigation_method": reviewed(row[layer["method"]], layers.IRRIGATION_METHODS, left_out) if layer.get("method") else None,
        "irrigated_area_ha": area if area and area > 0 else None,
        "maximum_rate": rate,
        "volumes": volumes,
        "commenced": day(row[layer["commenced"]]) if layer["commenced"] else None,
        "expires": expires,
        "past_expiry_date": expires < datetime.now(NZ).date().isoformat() if expires else None,
        "notes": notes,
        "source_url": layer["url"],
    }


def collapse(takes: list[tuple[str | None, dict]]) -> list[dict]:
    """One consent can be drawn at several points. Repeating it would double-count the water."""
    merged: dict[str, dict] = {}
    results = []
    for consent, take in takes:
        key = json.dumps([consent, {k: v for k, v in take.items() if k != "distance_km"}], sort_keys=True) if consent else None
        if key and key in merged:
            first = merged[key]
            first["points_in_range"] += 1
            if take["distance_km"] is not None and (first["distance_km"] is None or take["distance_km"] < first["distance_km"]):
                first["distance_km"] = take["distance_km"]
            continue
        take["points_in_range"] = 1
        results.append(take)
        if key:
            merged[key] = take
    return sorted(results, key=lambda t: (t["distance_km"] is None, t["distance_km"]))


def takes(council: str, lat: float, lon: float, km: float, numbers: bool) -> tuple[list[dict], dict]:
    found, states, left_out, points, excluded = [], [], [], 0, 0
    for layer in layers.TAKES[council]:
        fields = layers.take_fields(layer)
        oid, state = layer_info(layer, fields)
        rows = read_rows(layer, oid, fields, near_query(layer["where"], lat, lon, km), True)
        if layer["left_out"]:
            # Count everything in range, so a point with a blank or new status is counted too.
            every = fetch(f"{layer['url']}/query", near_query("1=1", lat, lon, km) | {"returnCountOnly": "true"}).get("count")
            if type(every) is not int or every < len(rows):
                raise SourceChanged("map service did not return a full count")
            excluded += every - len(rows)
        states.append(state | {"unit_basis": layer["unit_basis"], "note": layer["note"]})
        points += len(rows)
        for row, geometry in rows:
            raw = str(row[layer["id"]] or "").strip()
            consent = raw if layer["id_pattern"].fullmatch(raw) else None
            take = make_take(council, layer, row, distance_km(lat, lon, geometry), left_out)
            if numbers:
                take["consent_number"] = consent
            found.append((consent, take))
    results = collapse(found)
    info = {"points_read": points, "layers": states, "coverage": layers.COUNCILS[council]["takes"], "left_out_not_matched": excluded, "text_values_withheld": len(left_out),
            "warnings": layer_warnings(states)}
    if excluded:
        info["warnings"].append(f"{excluded} points in range are not marked by the council as a granted consent, and are left out. They may be applications, inactive consents, or points whose status is blank or new.")
    if left_out:
        info["warnings"].append(f"{len(left_out)} text values were not on the reviewed list and were left out, in case they held a name.")
    info["warnings"].append("Do not add these rates together. Consents can share a limit, and not all are used at once.")
    return results, info


# --- allocation -----------------------------------------------------------

def allocation(council: str, lat: float, lon: float, km: float) -> tuple[list[dict], dict]:
    results, states = [], []
    for layer in layers.ALLOCATION[council]:
        fields = layers.allocation_fields(layer)
        oid, state = layer_info(layer, fields)
        reach = layer["kind"] == "river reach"
        rows = read_rows(layer, oid, fields, near_query("1=1", lat, lon, km if reach else None), reach)
        states.append(state)
        items = []
        for row, geometry in rows:
            item = make_allocation(council, layer, row)
            if reach:
                gap = distance_km(lat, lon, geometry)
                item["distance_km"] = round(gap, 2) if gap is not None else None
            items.append(item)
        if reach:
            items.sort(key=lambda i: (i["distance_km"] is None, i["distance_km"]))
        if not items:
            place = f"within {km:g} km of" if reach else "at"
            items = [{"council": council, "kind": layer["kind"], "state": "unknown", "reasons": [f"The council publishes no {layer['kind']} {place} this point. That does not mean water is available or unavailable."], "source_url": layer["url"]}]
        results += items
    info = {"layers": states, "coverage": layers.COUNCILS[council]["allocation"], "warnings": layer_warnings(states) + [ALLOCATION_WARNING]}
    return results, info


def make_allocation(council: str, layer: dict, row: dict) -> dict:
    common = layer["common_unit"]
    figures = {name: amount(row[layer[name][0]], layer[name][1], layer[name][2], common, may_be_negative=name == "remaining") if layer[name] else None for name in ("limit", "allocated", "remaining")}
    percent = number(row[layer["percent"]]) if layer["percent"] else None
    reasons = []
    if not any(layer[n] for n in ("limit", "allocated", "remaining")):
        reasons.append("The council's map layer gives the zone name but no allocation figures.")
    else:
        for name, spec in (("limit", layer["limit"]), ("allocated", layer["allocated"]), ("remaining", layer["remaining"])):
            if spec and (figures[name] is None or figures[name]["common"] is None):
                reasons.append(f"The published {name} figure is missing or negative.")
        limit, used, left = ((figures[n] or {}).get("common") for n in ("limit", "allocated", "remaining"))
        slack = max(1.0, (limit or 0) * 0.02)
        if None not in (limit, used, left) and min(abs(limit - used - left), abs(max(limit - used, 0) - left)) > slack:
            reasons.append("The published figures conflict: limit less allocated does not equal remaining.")
        if common == "l/s" and None not in (limit, left) and left > limit * 1.02:
            reasons.append("The published figures conflict: remaining is more than the limit.")
        if None not in (limit, used, percent) and limit > 0 and abs(used / limit * 100 - percent) > 1.5:
            reasons.append("The published percentage does not match the published amounts.")
    result = {
        "council": council, "kind": layer["kind"], "name": re.sub(r"\s+", " ", str(row[layer["name"]] or "")).strip() or None if layer["name"] else None,
        "state": "unknown" if reasons else "published", "reasons": reasons, **figures, "percent_allocated": percent,
        "note": layer["note"], "source_url": layer["url"],
    }
    if layer.get("low_flow"):
        flow = number(row[layer["low_flow"][0]])
        result["mean_annual_low_flow"] = {"published": flow, "published_unit": "l/s"} if flow is not None else None
    return result


# --- command line ---------------------------------------------------------

def council_name(value: str) -> str:
    key = value.strip().lower().replace(" ", "-")
    key = {"ecan": "canterbury", "bop": "bay-of-plenty", "boprc": "bay-of-plenty", "nrc": "northland", "wrc": "waikato"}.get(key, key)
    if key not in layers.COUNCILS:
        raise BadRequest(f"'{value}' is not covered. Choose from: {', '.join(layers.COUNCILS)}")
    return key


def ranged(low: float, high: float, kind=float):
    def parse(text: str):
        value = kind(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be from {low:g} to {high:g}")
        return value
    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    take = commands.add_parser("takes", help="consented water takes near a point")
    take.add_argument("--consent-numbers", action="store_true", help="include consent numbers; these lead to holders through public registers")
    share = commands.add_parser("allocation", help="published allocation figures at a point")
    for command, default, most in ((take, 5.0, 25), (share, 1.0, 5)):
        command.add_argument("--council", required=True)
        command.add_argument("--lat", type=float, required=True)
        command.add_argument("--lon", type=float, required=True)
        command.add_argument("--km", type=ranged(0.1, most), default=default, help="search radius" if command is take else "search radius for river reaches (Northland)")
        command.add_argument("--limit", type=ranged(1, 500, int), default=20)
    cover = commands.add_parser("coverage", help="councils covered and what each publishes")
    for command in (take, share, cover):
        command.add_argument("--json", action="store_true", help="print JSON")
    return parser


def meta_for(council: str | None) -> dict:
    if council not in layers.COUNCILS:
        return provenance(f"{layers.CANTERBURY}/Resource_Consents_Active/MapServer", "Regional councils (each result names its own)")
    info = layers.COUNCILS[council]
    return provenance(layers.TAKES[council][0]["url"], info["publisher"], licence=info["licence"])


def run(args) -> dict:
    if args.command == "coverage":
        rows = [{"council": k, "publisher": v["publisher"], "takes": v["takes"], "allocation": v["allocation"], "licence": v["licence"], "source_url": layers.TAKES[k][0]["url"]} for k, v in layers.COUNCILS.items()]
        return result_envelope(rows, meta_for(None))
    south, west, north, east = layers.COUNCILS[args.council]["box"]
    if not (south <= args.lat <= north and west <= args.lon <= east):
        raise BadRequest(f"that point is not in the {args.council} region. Check --lat (negative), --lon and --council.")
    # Only takes and river reaches are searched by distance. Other allocation units are looked up at the point.
    circle = args.command == "takes" or any(layer["kind"] == "river reach" for layer in layers.ALLOCATION[args.council])
    regions, region_warnings = check_region(args.council, args.lat, args.lon, args.km if circle else None)
    if args.command == "takes":
        rows, info = takes(args.council, args.lat, args.lon, args.km, args.consent_numbers)
    else:
        rows, info = allocation(args.council, args.lat, args.lon, args.km)
    meta = meta_for(args.council) | info
    meta["source_url"] = info["layers"][0]["source_url"]
    meta["regions_in_range"] = regions
    meta["warnings"] = meta["warnings"] + region_warnings
    dates = [s["data_updated"] for s in info["layers"] if s["data_updated"]]
    if dates:
        meta["latest_data"] = min(dates)
    meta |= {"total": len(rows), "returned": min(len(rows), args.limit), "all_pages_read": True}
    if len(rows) > args.limit:
        meta["warnings"].append(f"Showing {args.limit} of {len(rows)}. Raise --limit to see more.")
    return result_envelope(rows[: args.limit], meta)


def plain(value: float) -> str:
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def show_amount(item: dict | None) -> str:
    if not item:
        return "not published"
    text = f"{plain(item['published'])} {item['published_unit']}"
    if item["common"] is not None and item["common_unit"] != item["published_unit"]:
        text += f" ({plain(round(item['common'], 1))} {item['common_unit']})"
    return text + (f" [{item['note']}]" if item.get("note") else "")


def print_text(command: str, envelope: dict) -> None:
    meta, rows = envelope["meta"], envelope["results"]
    if command == "coverage":
        for row in rows:
            print(f"{row['publisher']} ({row['council']})\n  Takes: {row['takes']}\n  Allocation: {row['allocation']}\n  Licence: {row['licence']}")
        return
    if command == "takes" and not rows:
        print(f"{meta['publisher']} publishes no consented takes in range.")
    for row in rows:
        if command == "takes":
            head = [f"{row['distance_km']} km" if row["distance_km"] is not None else "distance unknown", row["take_type"] or "type not shown", row["water_body"], ", ".join(row["uses"]), row.get("consent_number")]
            print("; ".join(h for h in head if h))
            print(f"  Maximum rate: {show_amount(row['maximum_rate'])}")
            for item in row["volumes"]:
                print(f"  Volume ({item['kind'].replace('_', ' ')}): {show_amount(item)}")
            print(f"  Status: {row['status'] or 'not published'}. Expires: {row['expires'] or 'not published'}" + (" (date has passed)" if row["past_expiry_date"] else ""))
            if row["points_in_range"] > 1:
                print(f"  Drawn at {row['points_in_range']} points in range; counted once.")
            continue
        print(f"{row.get('name') or 'Unnamed'} ({row['kind']})" + (f", {row['distance_km']} km" if row.get("distance_km") is not None else ""))
        if row["state"] == "unknown":
            print("  Allocation: UNKNOWN. " + " ".join(row["reasons"]))
        for name in ("limit", "allocated", "remaining"):
            if row.get(name):
                print(f"  {name.capitalize()}: {show_amount(row[name])}")
        if row.get("percent_allocated") is not None:
            print(f"  Allocated: {row['percent_allocated']:.1f}%")
        if row.get("note"):
            print(f"  {row['note']}")
    print(f"\n{meta['publisher']}. Showing {meta['returned']} of {meta['total']}. Retrieved {meta['retrieved_at']}")
    for state in meta["layers"]:
        print(f"Source: {state['source_url']} (updated {state['data_updated'] or 'date not stated'})")
    print(f"Covers: {meta['coverage']}\nLicence: {meta['licence']}")
    for warning in meta["warnings"]:
        print(f"Warning: {warning}")


def fail(code: int, message: str, council: str | None, as_json: bool, retry_after: str | None = None) -> int:
    if as_json:
        print(json.dumps(error_envelope(code, message, meta_for(council), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"Error: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json, council = "--json" in argv, None
    try:
        args = build_parser().parse_args(argv)
        if args.command != "coverage":
            council = args.council = council_name(args.council)
        envelope = run(args)
    except BadRequest as exc:
        return fail(2, str(exc), council, as_json)
    except nzfetch.RateLimited as exc:
        return fail(4, f"network error: rate limited: {exc}", council, as_json, exc.retry_after)
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: {exc}", council, as_json)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", council, as_json)
    except SourceChanged as exc:
        return fail(6, f"the council's data is not in the reviewed format: {exc}", council, as_json)
    if as_json:
        print(json.dumps(envelope, indent=2, ensure_ascii=False))
    else:
        print_text(args.command, envelope)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
