#!/usr/bin/env python3
"""District plan zone and overlays at a point, for the New Zealand councils with a proven public layer."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import plans
from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

PUBLISHER = "New Zealand councils"
HOSTS = {
    "gis.wcc.govt.nz",
    "services.arcgis.com",
    "services1.arcgis.com",
    "services2.arcgis.com",
    "services6.arcgis.com",
    "services7.arcgis.com",
    "services9.arcgis.com",
}
LANDING = plans.PLANS["076"]["link"]
STALE_AFTER_DAYS = 365
LABEL_ONLY = "This is the council's map label only. It doesn't say what may be built or done on the site; the plan's rules and the council do."
OVERLAYS_NOT_CLEAR = (
    "Only the listed overlays were checked, and only where they are mapped as areas. An empty list doesn't mean the site has no restrictions."
)


class InputError(ValueError):
    """Bad arguments, reported as a JSON error when --json is used."""


class SourceChanged(Exception):
    """A council layer no longer has the structure this reader needs."""


class SourceError(Exception):
    """A council service answered with an error of its own."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    zone = commands.add_parser("zone", help="district plan zone at a point")
    overlays = commands.add_parser("overlays", help="mapped overlays, precincts and designations at a point")
    for child in (zone, overlays):
        child.add_argument("--lat", type=float, required=True, help="WGS84 latitude")
        child.add_argument("--lon", type=float, required=True, help="WGS84 longitude")
    councils = commands.add_parser("councils", help="list covered councils, their plan, status and terms")
    for child in (zone, overlays, councils):
        child.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def get(url: str, *, post: bool = False, **params: Any) -> dict[str, Any]:
    """Read one ArcGIS answer. `post` sends a long query in the body; it is still a read."""
    query = urllib.parse.urlencode({**params, "f": "json"})
    if post:
        payload = nzfetch.fetch_json(url, data=query.encode(), timeout=30, allowed_hosts=HOSTS)
    else:
        payload = nzfetch.fetch_json(f"{url}?{query}", timeout=30, allowed_hosts=HOSTS)
    if not isinstance(payload, dict):
        raise SourceChanged(f"{url} did not return a JSON object")
    error = payload.get("error")
    if error:
        # ArcGIS reports its own errors with HTTP 200.
        detail = error if isinstance(error, dict) else {}
        if detail.get("code") in {401, 403, 498, 499}:
            raise nzfetch.Blocked(f"{url} now needs a sign-in")
        message = f"{url}: {detail.get('message') or detail.get('code') or 'unknown service error'}"
        # 5xx is trouble at the service; anything else rejects the query, as when a field or layer has gone.
        raise (SourceError if isinstance(detail.get("code"), int) and detail["code"] >= 500 else SourceChanged)(message)
    return payload


def point_query(layer: str, lat: float, lon: float, fields: list[str]) -> list[dict[str, Any]]:
    payload = get(
        layer + "/query",
        geometry=f"{lon},{lat}",
        geometryType="esriGeometryPoint",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        outFields=",".join(dict.fromkeys(fields)) or "OBJECTID",
        returnGeometry="false",
    )
    return read_features(payload, layer, fields)


def read_features(payload: dict[str, Any], layer: str, fields: list[str]) -> list[dict[str, Any]]:
    features = payload.get("features")
    if not isinstance(features, list):
        raise SourceChanged(f"{layer} returned no feature list")
    if payload.get("exceededTransferLimit"):
        raise SourceChanged(f"{layer} cut its answer short")
    rows = []
    for feature in features:
        row = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or any(field not in row for field in fields):
            raise SourceChanged(f"{layer} no longer has the expected fields")
        rows.append(row)
    return rows


def text(value: Any) -> str | None:
    cleaned = " ".join(str(value).split()) if value is not None else ""
    return cleaned if cleaned and cleaned.casefold() not in {"null", "none", "<null>"} else None


def code_lists(metadata: dict[str, Any]) -> dict[str, dict[Any, str]]:
    """The layer's own names for coded values."""
    return {
        field["name"]: {item["code"]: item["name"] for item in field["domain"]["codedValues"]}
        for field in metadata.get("fields") or []
        if (field.get("domain") or {}).get("codedValues")
    }


def decode(row: dict[str, Any], field: str | None, codes: dict[str, dict[Any, str]]) -> str | None:
    value = row.get(field) if field else None
    if text(value) is None:
        return None
    if field in codes:
        if value in codes[field]:
            return text(codes[field][value])
        raise SourceChanged(f"{field} holds a code ({value}) that the layer doesn't explain")
    if isinstance(value, int) and field in {"ZONE", "VERSIONSTATUS", "STATUS", "PRECINCT"}:
        raise SourceChanged(f"the layer no longer explains its {field} codes")
    return text(value)


def edited(metadata: dict[str, Any]) -> str | None:
    info = metadata.get("editingInfo") or {}
    stamp = info.get("dataLastEditDate") or info.get("lastEditDate")
    if not isinstance(stamp, (int, float)):
        return None
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).date().isoformat()


def find_council(lat: float, lon: float) -> tuple[str | None, str | None]:
    rows = point_query(plans.TERRITORIAL, lat, lon, [plans.TERRITORIAL_CODE, plans.TERRITORIAL_NAME])
    if len(rows) > 1:
        raise SourceChanged("the council boundary layer returned more than one council")
    if not rows or rows[0][plans.TERRITORIAL_CODE] == "999":
        return None, None
    return rows[0][plans.TERRITORIAL_CODE], rows[0][plans.TERRITORIAL_NAME]


def plan_summary(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": plan["plan"],
        "status": plan["status"] or "given for each zone",
        "status_basis": plan["status_basis"],
        "link": plan["link"],
        "licence": plan["licence"] or "none stated",
        "terms": plan["terms"],
    }


def zone_answer(record: dict[str, Any], plan: dict[str, Any], lat: float, lon: float, meta: dict[str, Any]) -> None:
    metadata = get(plan["layer"])
    codes = code_lists(metadata)
    single = [plan[key] for key in ("code_field", "group_field", "status_field", "link_field") if plan[key]]
    fields = [*plan["zone_fields"], *single]
    known = {field.get("name") for field in metadata.get("fields") or []}
    if not set(fields) <= known:
        raise SourceChanged(f"{plan['layer']} no longer has field(s) {', '.join(sorted(set(fields) - known))}")
    warnings = meta["warnings"]
    zones = []
    for row in point_query(plan["layer"], lat, lon, fields):
        name = next((value for value in (decode(row, field, codes) for field in plan["zone_fields"]) if value), None)
        if name is None:
            raise SourceChanged("the council's layer has an area here with no zone name")
        zone = {
            "zone": name,
            "code": decode(row, plan["code_field"], codes),
            "group": decode(row, plan["group_field"], codes),
            "status": decode(row, plan["status_field"], codes) or plan["status"] or "not stated",
            "link": decode(row, plan["link_field"], codes) or plan["link"],
        }
        if zone not in zones:
            zones.append(zone)
    record["zones"] = zones
    record["result"] = "zone_found" if zones else "no_zone_at_point"
    date = edited(metadata)
    if date:
        meta["latest_data"] = date
        if (datetime.now(timezone.utc).date() - datetime.fromisoformat(date).date()).days > STALE_AFTER_DAYS:
            warnings.append(f"The council last edited this layer on {date}, so later plan changes may be missing.")
    else:
        warnings.append("The council's layer doesn't give the date of its data.")
    if not zones:
        warnings.append(
            "The council is covered, but its layer has no zone at this exact point. Roads and water are often left out. "
            "Try a point inside the property; this doesn't mean the land has no zone."
        )
    if len(zones) > 1:
        warnings.append(f"The layer returned {len(zones)} zones at this point. The point may be on a boundary, or zones may overlap.")
    if any(zone["zone"] in plan["road_zones"] for zone in zones):
        warnings.append("This point is on land the plan maps as road or transport. For a property, use a point inside the site.")
    if any(zone["zone"] == "Hauraki Gulf Islands" for zone in zones):
        warnings.append("The Unitary Plan doesn't zone this land. It has a separate Hauraki Gulf Islands district plan.")
    if zones and plan["note"]:
        warnings.append(plan["note"])
    if zones:
        warnings.append(LABEL_ONLY)


def overlay_row(title: str, layer: str, names: list[str | None], reference: str | None, status: str | None) -> dict[str, Any]:
    kept = list(dict.fromkeys(name for name in names if name))
    return {"overlay": title, "name": "; ".join(kept) or None, "reference": reference, "status": status, "source_url": layer}


def separate_layers(layers: list[plans.Overlay], lat: float, lon: float) -> tuple[list, list, list]:
    found, checked, failed = [], [], []
    for title, layer, names, reference, status in layers:
        fields = [*names, *([reference] if reference else []), *([status] if status else [])]
        try:
            rows = point_query(layer, lat, lon, fields)
            codes = code_lists(get(layer)) if rows and fields else {}
            found += [
                overlay_row(title, layer, [decode(row, name, codes) for name in names], decode(row, reference, codes), decode(row, status, codes))
                for row in rows
            ]
            checked.append(title)
        except (nzfetch.FetchError, SourceError, SourceChanged) as exc:
            changed = isinstance(exc, (nzfetch.UnexpectedReply, SourceChanged))
            failed.append({"overlay": title, "error": str(exc), "type": "schema_failure" if changed else "upstream_unavailable"})
    return found, checked, failed


def wellington(lat: float, lon: float) -> tuple[list, list, list]:
    listing = {layer.get("id"): text(layer.get("name")) for layer in get(plans.WELLINGTON).get("layers") or []}
    wanted = [number for number in plans.WELLINGTON_LAYERS if number in listing]
    failed = [
        {"overlay": f"layer {number}", "error": "no longer in the council's map service"}
        for number in plans.WELLINGTON_LAYERS
        if number not in listing
    ]
    if not wanted:
        raise SourceChanged("none of the expected overlay layers are in the council's map service")
    payload = get(
        plans.WELLINGTON + "/identify",
        geometry=f"{lon},{lat}",
        geometryType="esriGeometryPoint",
        sr=4326,
        layers="all:" + ",".join(map(str, wanted)),
        tolerance=0,
        mapExtent=f"{lon - 0.001},{lat - 0.001},{lon + 0.001},{lat + 0.001}",
        imageDisplay="100,100,96",
        returnGeometry="false",
    )
    results = payload.get("results")
    if not isinstance(results, list):
        raise SourceChanged("the council's map service returned no result list")
    found = []
    for item in results:
        number = item.get("layerId")
        if number not in wanted or not isinstance(item.get("attributes"), dict):
            raise SourceChanged("the council's map service returned a layer that was not asked for")
        row = {key.replace(" ", "").replace("_", "").casefold(): value for key, value in item["attributes"].items()}
        appeal = number == plans.WELLINGTON_APPEALS
        names = [text(row.get("description"))] if appeal else [text(row.get(key)) for key in plans.WELLINGTON_NAMES]
        reference = next((text(row.get(key)) for key in plans.WELLINGTON_REFERENCES if text(row.get(key))), None)
        status = None if appeal else text(row.get("status"))
        found.append(overlay_row(listing[number] or f"layer {number}", f"{plans.WELLINGTON}/{number}", names, reference, status))
    return found, [listing[number] for number in wanted], failed


def new_plymouth(lat: float, lon: float) -> tuple[list, list, list]:
    definitions = [
        {"layerId": number, "where": "1=1", "outFields": ",".join([*names, *([reference] if reference else [])]) or "OBJECTID"}
        for number, (_title, names, reference) in plans.NEW_PLYMOUTH_LAYERS.items()
    ]
    payload = get(
        plans.NEW_PLYMOUTH + "/query",
        post=True,
        layerDefs=json.dumps(definitions),
        geometry=f"{lon},{lat}",
        geometryType="esriGeometryPoint",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        returnGeometry="false",
    )
    answers = {layer.get("id"): layer for layer in payload.get("layers") or [] if isinstance(layer, dict)}
    found, checked, failed = [], [], []
    for number, (title, names, reference) in plans.NEW_PLYMOUTH_LAYERS.items():
        try:
            if number not in answers:
                raise SourceChanged("no longer in the council's service")
            fields = [*names, *([reference] if reference else [])]
            rows = read_features(answers[number], title, fields)
            found += [
                overlay_row(title, f"{plans.NEW_PLYMOUTH}/{number}", [text(row[name]) for name in names], text(row[reference]) if reference else None, None)
                for row in rows
            ]
            checked.append(title)
        except SourceChanged as exc:
            failed.append({"overlay": title, "error": str(exc)})
    for total, part in zip((found, checked, failed), separate_layers(plans.NEW_PLYMOUTH_SEPARATE, lat, lon)):
        total += part
    return found, checked, failed


def overlay_answer(record: dict[str, Any], plan: dict[str, Any], lat: float, lon: float, meta: dict[str, Any]) -> None:
    source = plan["overlays"]
    if source is None:
        record.update(result="overlays_not_available", overlays=None, checked=[], failed=[], complete=False)
        meta["warnings"].append(
            "This skill has no overlay layer for this council, so overlays are unknown here. Check the council's plan at the link."
        )
        return
    if source == "wellington":
        found, checked, failed = wellington(lat, lon)
        meta["source_url"] = plans.WELLINGTON
    elif source == "new_plymouth":
        found, checked, failed = new_plymouth(lat, lon)
        meta["source_url"] = plans.NEW_PLYMOUTH
    else:
        found, checked, failed = separate_layers(source, lat, lon)
        meta["source_url"] = source[0][1]
    if not checked:
        changed = [item for item in failed if item.get("type") != "upstream_unavailable"]
        raise (SourceChanged if changed else SourceError)(f"no overlay layer could be read; the first error was: {(changed or failed)[0]['error']}")
    unique = [row for index, row in enumerate(found) if row not in found[:index]]
    record.update(
        result="overlays_found" if unique else "none_of_the_checked_overlays",
        overlays=unique,
        checked=checked,
        failed=failed,
        complete=not failed,
    )
    if failed:
        missing = "; ".join(item["overlay"] for item in failed)
        meta["warnings"].append(f"Partial: {len(failed)} of {len(failed) + len(checked)} overlay layers could not be read, so these are unknown: {missing}.")
    meta["warnings"] += [OVERLAYS_NOT_CLEAR, LABEL_ONLY]
    if plan["note"]:
        meta["warnings"].append(plan["note"])


def check_point(lat: float, lon: float) -> None:
    # Written so NaN fails too. The Chatham Islands are at about 176 degrees west.
    if not (-53 <= lat <= -29 and (160 <= lon <= 180 or -180 <= lon <= -175)):
        raise InputError("the point is outside New Zealand; check that latitude and longitude aren't swapped")


def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "councils":
        meta = {**provenance(LANDING, PUBLISHER), "warnings": ["This list is built into the skill and was checked on 22 December 2026."]}
        return result_envelope(
            [
                {
                    "area": plan["area"],
                    "territorial_authority_code": code,
                    "plan": plan_summary(plan),
                    "note": plan["note"],
                    "overlays_available": plan["overlays"] is not None,
                    "layer": plan["layer"],
                }
                for code, plan in sorted(plans.PLANS.items(), key=lambda item: (item[1]["area"], item[1]["plan"]))
            ],
            meta,
        )
    check_point(args.lat, args.lon)
    code, name = find_council(args.lat, args.lon)
    record: dict[str, Any] = {"point": {"lat": args.lat, "lon": args.lon}, "council": name, "covered": code in plans.PLANS}
    if code not in plans.PLANS:
        meta = {**provenance(plans.TERRITORIAL, "Stats NZ (council boundaries)", licence=plans.CC_BY), "warnings": []}
        record["result"] = "not_covered"
        where = f"{name} is not covered" if name else "This point is outside every council area, so it is not covered"
        meta["warnings"].append(f"{where} by this skill. That says nothing about the land's zone or restrictions; ask the council.")
        return result_envelope([record], meta)
    plan = plans.PLANS[code]
    meta = {**provenance(plan["layer"], f"{name} (council layer)", licence=plan["licence"]), "warnings": []}
    record["plan"] = plan_summary(plan)
    (zone_answer if args.command == "zone" else overlay_answer)(record, plan, args.lat, args.lon, meta)
    return result_envelope([record], meta)


def print_human(command: str, payload: dict[str, Any]) -> None:
    meta = payload["meta"]
    for row in payload["results"]:
        if command == "councils":
            plan = row["plan"]
            overlays = "zone and overlays" if row["overlays_available"] else "zone only"
            print(f"{row['area']}: {plan['name']} | status: {plan['status']} | {overlays} | {plan['licence']} | {plan['link']}")
            continue
        print(f"Council: {row['council'] or 'none'} ({'covered' if row['covered'] else 'not covered'})")
        if row["covered"]:
            print(f"Plan: {row['plan']['name']} | {row['plan']['link']}")
        for zone in row.get("zones", []):
            label = f"{zone['zone']} ({zone['code']})" if zone["code"] and zone["code"] != zone["zone"] else zone["zone"]
            print(f"Zone: {label} | status: {zone['status']} | {zone['link']}")
        for overlay in row.get("overlays") or []:
            parts = [overlay["name"], overlay["reference"], f"status: {overlay['status']}" if overlay["status"] else None]
            print(f"Overlay: {overlay['overlay']}" + "".join(f" | {part}" for part in parts if part))
        if "checked" in row and row["checked"]:
            print(f"Checked {len(row['checked'])} overlay layers; {len(row['failed'])} could not be read.")
    for warning in meta["warnings"]:
        print(f"Note: {warning}")
    print(f"Source: {meta['source_url']}")
    print(f"Data edited: {meta.get('latest_data', 'not stated')}; retrieved {meta['retrieved_at']}; licence: {meta.get('licence', 'none stated')}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        payload = run(args)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: {exc}"
        retry_after = getattr(exc, "retry_after", None)
    except (nzfetch.UnexpectedReply, SourceChanged) as exc:
        code, message = 6, f"source schema changed: {exc}"
    except (nzfetch.FetchError, SourceError) as exc:
        code, message = 5, f"network error: {exc}"
    else:
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print_human(args.command, payload)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(LANDING, PUBLISHER), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-district-plan: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
