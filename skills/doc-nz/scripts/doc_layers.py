#!/usr/bin/env python3
"""DOC open map layers: huts, campsites, tracks, pesticide blocks, hunting areas.

Every query pages to the end and is checked against the layer's own row count, so
a short read is an error and never a quietly smaller answer.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import time
import unicodedata
import urllib.parse
from typing import Any, Callable

import json_reply
import nzfetch
import nztime

LAYER_ROOT = "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/"
PUBLISHER = "Department of Conservation"
LICENCE = "CC BY 4.0; attribute the Department of Conservation"
PESTICIDE_PAGE = "https://www.doc.govt.nz/nature/pests-and-threats/pesticide-summaries/"
HUNTING_PAGE = "https://www.doc.govt.nz/parks-and-recreation/things-to-do/hunting/"
ALERTS_PAGE = "https://www.doc.govt.nz/parks-and-recreation/know-before-you-go/alerts/"
MAX_PAGES = 20
# Longest gap DOC's own refresh promise allows before we call a layer stale.
PLACES_MAX_AGE_DAYS = 21  # "refreshed weekly"
PESTICIDE_MAX_AGE_DAYS = 3  # "refreshed daily"

PLACE_LAYERS = {
    "hut": "DOC_Huts_Open_Data",
    "campsite": "DOC_Campsites_Open_Data",
    "track": "DOC_Tracks_Open_Data",
}
PESTICIDE_LAYERS = {
    "laid": "Pesticides_HaveBeenLaid_HFV",
    "planned": "Pesticides_WillBeLaid_HFV",
    "proposed": "Pesticides_ProposedApplication_HFV",
}
PESTICIDE_STATUS_MEANING = {
    "laid": "DOC: pesticides have been laid in the area, or the application is imminent",
    "planned": "DOC: the application has permission to proceed; exact timing could change",
    "proposed": "DOC: planned, but details are not confirmed and it may not proceed",
}
HUNTING_LAYER = "DOC_Recreational_Hunting_Areas"

# DOC stores 1080 as "Sodium fluoroacetate", so the everyday name matches nothing.
PESTICIDE_ALIASES = {
    "1080": "sodium fluoroacetate",
    "ten eighty": "sodium fluoroacetate",
    "sodium monofluoroacetate": "sodium fluoroacetate",
    "papp": "para aminopropiophenone",
    "vespex": "fipronil",
}
PESTICIDE_LIMITS = (
    "Covers only land DOC administers: blocks are cut off at the edge of public conservation land. "
    "It leaves out private and council land, islands closed to the public, rodent control in huts and "
    "buildings, herbicides, and single wasp nests."
)
PESTICIDE_SIGNS = (
    "Signs on site are the definitive sign that poison is present. Check DOC's pesticide summary or the "
    "local DOC office before you go: "
) + PESTICIDE_PAGE

REQUIRED_CHARACTERISTICS = {
    "hut": ("USER_STATUS", "WEB_HUT_BUNKS", "WEB_FACILITIES_HUT"),
    "campsite": ("USER_STATUS", "WEB_DOGS_ALLOWED", "WEB_FACILITIES_CAMP"),
    "track": ("USER_STATUS", "WEB_DOGS_ALLOWED", "WEB_CATEGORY_TRACK"),
}
USER_STATUS = {"OPEN": "open", "CLSD": "closed"}


class LayerError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


def fold(value: Any) -> str:
    """Lower-case, drop macrons and punctuation, so 'Kā' matches 'ka'."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    text = re.sub(r"['’`]", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def matches(query: str, *fields: Any) -> bool:
    haystack = fold(" ".join(str(field or "") for field in fields))
    return all(token in haystack for token in fold(query).split())


def nz_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayerError(f"DOC layer date is not a number: {value!r}", 6)
    return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).astimezone(nztime.NZ).date().isoformat()


def parse_near(value: str) -> tuple[float, float]:
    try:
        lat, lon = (float(part) for part in value.split(","))
    except ValueError:
        raise LayerError("--near must be LAT,LON in decimal degrees, for example --near=-37.04,175.71", 2) from None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise LayerError("--near must be finite numbers", 2)
    if not (-55 <= lat <= -28 and (160 <= lon <= 180 or -180 <= lon <= -174)):
        raise LayerError(f"--near {value} is not in New Zealand; give latitude first, for example --near=-37.04,175.71", 2)
    return lat, lon


# --- geometry -------------------------------------------------------------

def _plane(origin: tuple[float, float], point: list[float]) -> tuple[float, float]:
    lat0, lon0 = origin
    dlon = (point[0] - lon0 + 540) % 360 - 180
    return dlon * 111.195 * math.cos(math.radians(lat0)), (point[1] - lat0) * 111.195


def distance_km(origin: tuple[float, float], geometry: dict[str, Any] | None) -> float | None:
    """Kilometres from origin to a point, line or polygon; 0 when inside a polygon."""
    if not geometry:
        return None
    if "x" in geometry:
        if geometry["x"] is None or geometry.get("y") is None:
            return None
        return math.hypot(*_plane(origin, [geometry["x"], geometry["y"]]))
    parts = geometry.get("rings") or geometry.get("paths")
    if not parts:
        return None
    best = math.inf
    inside = False
    for part in parts:
        points = [_plane(origin, p) for p in part]
        if len(points) == 1:
            best = min(best, math.hypot(*points[0]))
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = 0.0 if length == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
            if "rings" in geometry and (ay > 0) != (by > 0) and ax + (-ay / (by - ay)) * (bx - ax) > 0:
                inside = not inside
    return 0.0 if inside else (best if math.isfinite(best) else None)


def reference_point(geometry: dict[str, Any] | None) -> tuple[float, float] | None:
    """A lat/lon on or in the feature: the point itself, or a middle vertex."""
    if not geometry:
        return None
    if geometry.get("x") is not None and geometry.get("y") is not None:
        return round(geometry["y"], 6), round(geometry["x"], 6)
    parts = geometry.get("rings") or geometry.get("paths")
    if not parts:
        return None
    longest = max(parts, key=len)
    x, y = longest[len(longest) // 2][:2]
    return round(y, 6), round(x, 6)


# --- fetching -------------------------------------------------------------

def _get(url: str) -> dict[str, Any]:
    url += f"&_={time.time_ns()}"  # ArcGIS keeps copies of replies by address, and an old copy would hide a refresh
    try:
        data = json_reply.fetch_json(url, timeout=25)
    except nzfetch.Blocked as exc:
        raise LayerError(f"network error: DOC map layer blocked: {exc}", 4) from exc
    except nzfetch.FetchError as exc:
        code = 6 if "invalid json" in str(exc).lower() else 5
        raise LayerError(f"DOC map layer unavailable: {exc}", code) from exc
    if not isinstance(data, dict):
        raise LayerError("DOC map layer returned an unexpected JSON shape", 6)
    if "error" in data:  # ArcGIS reports failures inside an HTTP 200
        error = data["error"] if isinstance(data["error"], dict) else {}
        raise LayerError(f"DOC map layer error {error.get('code')}: {error.get('message')}", 5)
    return data


def layer_url(service: str) -> str:
    return f"{LAYER_ROOT}{service}/FeatureServer/0"


def layer_edited(service: str) -> dt.datetime:
    info = _get(layer_url(service) + "?f=json").get("editingInfo") or {}
    edited = info.get("dataLastEditDate") or info.get("lastEditDate")
    if not isinstance(edited, (int, float)):
        raise LayerError(f"{service}: the layer no longer states when it was last edited", 6)
    return dt.datetime.fromtimestamp(edited / 1000, dt.timezone.utc)


def same_ids(endpoint: str, base: dict[str, Any], held: list[Any]) -> bool:
    """Whether the rows read are the ones the layer has now."""
    now = _get(endpoint + urllib.parse.urlencode({**base, "returnIdsOnly": "true"})).get("objectIds")
    return isinstance(now, list) and sorted(now) == sorted(held)


def query_layer(
    service: str,
    *,
    near: tuple[float, float] | None = None,
    radius_km: float | None = None,
    geometry: bool = False,
    where: str = "1=1",
    offset_degrees: float = 0.0001,
) -> list[dict[str, Any]]:
    base: dict[str, Any] = {"where": where, "f": "json"}
    if near is not None:
        base |= {
            "geometry": f"{near[1]},{near[0]}",
            "geometryType": "esriGeometryPoint",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
        }
        if radius_km is not None:
            base |= {"distance": round(radius_km * 1000, 1), "units": "esriSRUnit_Meter"}
    endpoint = layer_url(service) + "/query?"
    edited = layer_edited(service)
    count = _get(endpoint + urllib.parse.urlencode({**base, "returnCountOnly": "true"})).get("count")
    if not isinstance(count, int):
        raise LayerError(f"{service}: no row count in the reply", 6)
    if near is None and where == "1=1" and count == 0:
        raise LayerError(f"{service}: the whole layer is empty, which is not credible", 6)
    features: list[dict[str, Any]] = []
    page_params: dict[str, Any] = {**base, "outFields": "*", "orderByFields": "OBJECTID", "returnGeometry": str(geometry).lower()}
    if geometry:
        page_params |= {"outSR": 4326, "geometryPrecision": 6, "maxAllowableOffset": offset_degrees}
    for pages in range(MAX_PAGES):
        if len(features) >= count:
            break
        data = _get(endpoint + urllib.parse.urlencode({**page_params, "resultOffset": len(features)}))
        page = data.get("features")
        if not isinstance(page, list):
            raise LayerError(f"{service}: no feature list in the reply", 6)
        if not page:
            break
        features.extend(page)
    changed = LayerError(f"{service}: the layer changed while it was being read, so the answer could be partial or mixed up; try again", 5)
    if len(features) != count:
        if layer_edited(service) != edited:
            raise changed
        raise LayerError(f"{service}: read {len(features)} of {count} rows, so the answer would be partial", 6)
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("attributes"), dict):
            raise LayerError(f"{service}: malformed feature", 6)
        need(feature["attributes"], "OBJECTID")
    # If the layer is refreshed between two pages, a row can come twice or not at all, and the count can still be right.
    held = [feature["attributes"]["OBJECTID"] for feature in features]
    if len(set(held)) != count or (pages > 1 and (not same_ids(endpoint, base, held) or layer_edited(service) != edited)):
        raise changed
    return features


def same_edition(editions: dict[str, dt.datetime]) -> None:
    """Refuse an answer joined from several reads by OBJECTID if a layer was refreshed: DOC may then give a row's ID to another."""
    for service, edited in editions.items():
        if layer_edited(service) != edited:
            raise LayerError(f"{service}: the layer changed while it was being read, so the answer could be partial or mixed up; try again", 5)


def need(attributes: dict[str, Any], *names: str) -> None:
    missing = [name for name in names if name not in attributes]
    if missing:
        raise LayerError(f"DOC layer columns changed; missing {', '.join(missing)}", 6)


# --- normalising ----------------------------------------------------------

def split_list(value: Any) -> list[str]:
    return [part.strip() for part in str(value or "").split(",") if part.strip()]


def leading_int(value: Any) -> int | None:
    match = re.match(r"\s*(\d+)\b", str(value or ""))
    return int(match.group(1)) if match else None


def covering(service: str, features: list[dict[str, Any]], near: tuple[float, float] | None) -> set[Any]:
    """Which of these areas the point is in. DOC's server decides, because the outlines we fetch are simplified by about 10 metres."""
    if not features or near is None:
        return set()
    found = [feature["attributes"] for feature in query_layer(service, near=near)]
    for attributes in found:
        need(attributes, "OBJECTID")
    return {attributes["OBJECTID"] for attributes in found}


def add_inside(record: dict[str, Any], key: str, inside: set[Any]) -> None:
    record[key] = record["object_id"] in inside
    if record[key]:
        record["distance_km"] = 0.0
    elif record["distance_km"] == 0:
        record["distance_km"] = 0.01  # just outside: never print a distance that reads as inside


def characteristics(attributes: dict[str, Any]) -> dict[str, Any]:
    """Pair CharNameN with CharValueN. N means different things in each layer."""
    out: dict[str, Any] = {}
    for key, name in attributes.items():
        match = re.fullmatch(r"CharName(\d+)", key)
        if match and name:
            out[str(name)] = attributes.get(f"CharValue{match.group(1)}")
    return out


def normalize_place(kind: str, feature: dict[str, Any], origin: tuple[float, float] | None) -> dict[str, Any]:
    attributes = feature["attributes"]
    need(attributes, "TechObjectName", "FlocID", "SubObjectType")
    chars = characteristics(attributes)
    raw_status = chars.get("USER_STATUS")
    record: dict[str, Any] = {
        "type": kind,
        "name": attributes["TechObjectName"],
        "asset_id": attributes["FlocID"],
        "category": attributes["SubObjectType"],
        "status": USER_STATUS.get(raw_status or "", "unknown"),
        "status_code": raw_status,
        "public_use": chars.get("PUBLIC_USE") or "not stated",
        "object_id": attributes.get("OBJECTID"),
    }
    if kind == "hut":
        record["bunks"] = leading_int(chars.get("WEB_HUT_BUNKS"))
        record["facilities"] = split_list(chars.get("WEB_FACILITIES_HUT"))
        record["dogs"] = "not in this layer"
    elif kind == "campsite":
        record |= {
            "unpowered_sites": leading_int(chars.get("WEB_NUM_SITES_NON_POWER")),
            "powered_sites": leading_int(chars.get("WEB_NUM_SITES_POWER")),
            "facilities": split_list(chars.get("WEB_FACILITIES_CAMP")),
            "access": split_list(chars.get("WEB_ACCESS_CAMP")),
            "activities": split_list(chars.get("WEB_ACTIVITIES")),
            "accepted_passes": chars.get("WEB_ACCEPTED_PASSES"),
            "dogs": chars.get("WEB_DOGS_ALLOWED") or "not stated",
        }
    else:
        record |= {
            "track_category": chars.get("WEB_CATEGORY_TRACK"),
            "walking_duration": chars.get("WEB_WALKING_DURATION"),
            "track_type": chars.get("WEB_TRACK_TYPE"),
            "mountain_bike_grade": chars.get("WEB_MTB_CATEGORY"),
            "mountain_bike_duration": chars.get("WEB_MTB_DURATION"),
            "dogs": chars.get("WEB_DOGS_ALLOWED") or "not stated",
        }
    add_location(record, feature.get("geometry"), origin)
    return record


def add_location(record: dict[str, Any], geometry: dict[str, Any] | None, origin: tuple[float, float] | None) -> None:
    point = reference_point(geometry)
    if point:
        record["latitude"], record["longitude"] = point
    if origin is not None:
        km = distance_km(origin, geometry)
        record["distance_km"] = None if km is None else round(km, 2)


def lead_agency(value: Any) -> str | None:
    """Who runs the operation, as DOC publishes it, so people know who to ask."""
    return str(value or "").strip() or None


def normalize_block(status: str, feature: dict[str, Any], origin: tuple[float, float] | None, inside: set[Any]) -> dict[str, Any]:
    a = feature["attributes"]
    need(a, "BlockName", "AreaName", "Pesticide", "PesticideTradeName", "MethodName", "StartDate", "FinishDate", "CautionPeriod", "LeadAgency", "DateOfLastApplicationOrRemoval")
    record = {
        "status": status,
        "status_meaning": PESTICIDE_STATUS_MEANING[status],
        "block": a["BlockName"],
        "area": a["AreaName"],
        "pesticide": (a["Pesticide"] or "").strip() or "not stated",
        "common_name": "1080" if fold(a["Pesticide"]) == "sodium fluoroacetate" else None,
        "trade_name": a["PesticideTradeName"],
        "method": a["MethodName"],
        "start_date": nz_date(a["StartDate"]),
        "finish_date": nz_date(a["FinishDate"]),
        "last_application_or_removal_date": nz_date(a["DateOfLastApplicationOrRemoval"]),
        "caution_period": a["CautionPeriod"],
        "caution_period_unit": "months (the layer does not label the unit; DOC's notes use months)",
        "lead_agency": lead_agency(a["LeadAgency"]),
        "object_id": a.get("OBJECTID"),
    }
    add_location(record, feature.get("geometry"), origin)
    if origin is not None:
        add_inside(record, "point_is_inside_block", inside)
    return record


def normalize_hunting(feature: dict[str, Any], origin: tuple[float, float] | None, inside: set[Any]) -> dict[str, Any]:
    a = feature["attributes"]
    need(a, "HuntBlockName", "PermitArea", "BlockType", "HuntStatus", "DateConditions", "AccessConditions", "DogConditions", "SpecialConditions", "HuntingWebPage", "ModifiedDate")
    record = {
        "name": a["HuntBlockName"],
        "permit_area": a["PermitArea"],
        "block_type": a["BlockType"],
        "hunting_status": a["HuntStatus"] or "not stated",
        "date_conditions": a["DateConditions"] or "not stated",
        "access_conditions": a["AccessConditions"] or "not stated",
        "dog_conditions": a["DogConditions"] or "not stated",
        "special_conditions": a["SpecialConditions"] or "not stated",
        "doc_page": a["HuntingWebPage"] or HUNTING_PAGE,
        "record_modified": nz_date(a["ModifiedDate"]),
        "object_id": a.get("OBJECTID"),
    }
    add_location(record, feature.get("geometry"), origin)
    if origin is not None:
        add_inside(record, "point_is_inside_area", inside)
    return record


# --- commands -------------------------------------------------------------

def _meta(source_url: str, edited: dt.datetime | None = None, **extra: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "source_url": source_url,
        "publisher": PUBLISHER,
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "licence": LICENCE,
    }
    if edited:
        meta["latest_data"] = edited.isoformat(timespec="seconds").replace("+00:00", "Z")
        meta["latest_data_meaning"] = "when DOC last edited the oldest layer used"
    return meta | extra


def _stale_warning(service: str, edited: dt.datetime, limit_days: int) -> list[str]:
    age = (dt.datetime.now(dt.timezone.utc) - edited).days
    if age <= limit_days:
        return []
    return [f"STALE: {service} was last edited {age} days ago ({edited.date()}); DOC says it refreshes more often than that"]


def _area(args: Any) -> tuple[tuple[float, float] | None, float | None]:
    if args.near is None:
        if args.radius_km is not None:
            raise LayerError("--radius-km needs --near LAT,LON", 2)
        return None, None
    radius = 10.0 if args.radius_km is None else args.radius_km
    if not (math.isfinite(radius) and 0 < radius <= 100):
        raise LayerError("--radius-km must be more than 0 and at most 100", 2)
    return parse_near(args.near), radius


def _sort_key(record: dict[str, Any]) -> tuple:
    distance = record.get("distance_km")
    # A block whose distance could not be worked out goes first, not last.
    return (-1.0 if distance is None and "distance_km" in record else distance or 0.0, str(record.get("name") or record.get("block") or ""))


def _finish(records: list[dict[str, Any]], limit: int, meta: dict[str, Any]) -> dict[str, Any]:
    records.sort(key=_sort_key)
    shown = records[:limit]
    meta |= {"total_matches": len(records), "returned": len(shown), "truncated": len(shown) < len(records)}
    if meta["truncated"]:
        meta["warnings"].append(f"Only {len(shown)} of {len(records)} matches are shown; raise --limit to see the rest")
    return {"meta": meta, "results": shown}


def _locate(records: list[dict[str, Any]], service_for: Callable[[dict[str, Any]], str]) -> None:
    """Fill in a reference point for shown records read without geometry."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        if "latitude" not in record and isinstance(record.get("object_id"), int):
            groups.setdefault(service_for(record), []).append(record)
    for service, group in groups.items():
        for start in range(0, len(group), 100):
            chunk = group[start : start + 100]
            ids = ",".join(str(record["object_id"]) for record in chunk)
            found = {
                f["attributes"].get("OBJECTID"): f.get("geometry")
                for f in query_layer(service, where=f"OBJECTID IN ({ids})", geometry=True, offset_degrees=0.001)
            }
            for record in chunk:
                add_location(record, found.get(record["object_id"]), None)


def places(args: Any) -> dict[str, Any]:
    near, radius = _area(args)
    kinds = list(PLACE_LAYERS) if args.type == "all" else [args.type]
    if args.dogs and args.type == "hut":
        raise LayerError("DOC's hut layer has no dog rules, so --dogs cannot be answered for huts; check the hut's DOC page", 7)
    if args.dogs:
        kinds = [kind for kind in kinds if kind != "hut"]
    warnings: list[str] = []
    records: list[dict[str, Any]] = []
    editions: dict[str, dt.datetime] = {}
    layer_rows = {}
    for kind in kinds:
        service = PLACE_LAYERS[kind]
        edited = layer_edited(service)
        editions[service] = edited
        warnings += _stale_warning(service, edited, PLACES_MAX_AGE_DAYS)
        features = query_layer(service, near=near, radius_km=radius, geometry=near is not None or kind != "track")
        layer_rows[kind] = len(features)
        if features:
            seen = {name for feature in features for name in characteristics(feature["attributes"])}
            missing = [name for name in REQUIRED_CHARACTERISTICS[kind] if name not in seen]
            if missing:
                raise LayerError(f"{service}: characteristic names changed; missing {', '.join(missing)}", 6)
        records += [normalize_place(kind, feature, near) for feature in features]
    if args.query:
        records = [r for r in records if matches(args.query, r["name"])]
    if args.dogs:
        unstated = sum(r["dogs"] == "not stated" for r in records)
        records = [r for r in records if "dogs " in str(r["dogs"]).lower() and str(r["dogs"]).lower() != "no dogs"]
        warnings.append(f"{unstated} other matching places state no dog rule and are left out; huts have no dog rules in this data")
        if any("no dogs" in str(r["dogs"]).lower() for r in records):
            warnings.append("Some places here have a mixed rule, so dogs may be banned on part of them. Read the 'dogs' text and the DOC page before going")
    if args.open:
        unknown = sum(r["status"] == "unknown" for r in records)
        records = [r for r in records if r["status"] == "open"]
        if unknown:
            warnings.append(f"{unknown} other matching places have an unclear open/closed status and are left out")
    warnings.append(f"'open' here is a weekly asset flag, not a safety check. Read current alerts too: `alerts --region REGION` or {ALERTS_PAGE}")
    if not records:
        warnings.append("No match in DOC's layers. This does not prove the place does not exist: it may have another name or not be run by DOC")
    sources = [layer_url(PLACE_LAYERS[kind]) for kind in kinds]
    result = _finish(records, args.limit, _meta(sources[0], min(editions.values()), source_urls=sources, rows_searched=layer_rows, warnings=warnings))
    _locate(result["results"], lambda r: PLACE_LAYERS[r["type"]])
    same_edition(editions)
    return result


def _pesticide_needle(value: str) -> str:
    folded = fold(value)
    if not folded:
        raise LayerError("--pesticide is empty", 2)
    return PESTICIDE_ALIASES.get(folded, folded)


def _is_pesticide(record: dict[str, Any], needle: str) -> bool:
    text = fold(f"{record['pesticide']} {record['trade_name']}")
    if needle in text or record["pesticide"] == "not stated":
        return True
    return needle == "sodium fluoroacetate" and "1080" in fold(f"{text} {record['method']} {record['block']} {record['area']}").split()


def pesticides(args: Any) -> dict[str, Any]:
    near, radius = _area(args)
    statuses = list(PESTICIDE_LAYERS) if args.status == "all" else [args.status]
    needle = _pesticide_needle(args.pesticide) if args.pesticide else None
    warnings: list[str] = []
    records: list[dict[str, Any]] = []
    editions: dict[str, dt.datetime] = {}
    rows = {}
    for status in statuses:
        service = PESTICIDE_LAYERS[status]
        edited = layer_edited(service)
        editions[service] = edited
        warnings += _stale_warning(service, edited, PESTICIDE_MAX_AGE_DAYS)
        features = query_layer(service, near=near, radius_km=radius, geometry=near is not None)
        rows[status] = len(features)
        inside = covering(service, features, near)
        records += [normalize_block(status, feature, near, inside) for feature in features]
    if needle:
        known = {fold(f"{r['pesticide']} {r['trade_name']}") for r in records}
        if not any(needle in name for name in known):
            # Tell "none nearby" apart from a name DOC does not use anywhere.
            for service in PESTICIDE_LAYERS.values():
                known |= {fold(f"{f['attributes'].get('Pesticide')} {f['attributes'].get('PesticideTradeName')}") for f in query_layer(service)}
        if not any(needle in name for name in known) and needle not in PESTICIDE_ALIASES.values():
            raise LayerError(f"DOC lists no pesticide or trade name matching {args.pesticide!r}; run without --pesticide to see what is listed", 2)
        records = [r for r in records if _is_pesticide(r, needle)]
        warnings.append("Other pesticides may also be listed here; run without --pesticide to see them all")
    if args.query:
        records = [r for r in records if matches(args.query, r["block"], r["area"])]
        warnings.append("--query matches operation names only, which often leave out the local place name; --near is more reliable")
    if args.status != "all":
        warnings.append(f"Only '{args.status}' operations were checked; use --status all for the full picture")
    warnings += [PESTICIDE_LIMITS, PESTICIDE_SIGNS]
    sources = [layer_url(PESTICIDE_LAYERS[status]) for status in statuses]
    meta = _meta(sources[0], min(editions.values()), source_urls=sources, statuses_checked=statuses, blocks_checked=rows, warnings=warnings, finding="blocks_listed" if records else "none_listed")
    if not records:
        meta["finding_meaning"] = (
            "DOC lists no matching pesticide block on public conservation land for this search. "
            "This does NOT mean the area is free of poison or safe for dogs, children or food gathering."
        )
    result = _finish(records, args.limit, meta)
    _locate(result["results"], lambda r: PESTICIDE_LAYERS[r["status"]])
    same_edition(editions)
    return result


def hunting(args: Any) -> dict[str, Any]:
    near, radius = _area(args)
    if near is None and not args.query:
        raise LayerError("give --query NAME or --near LAT,LON", 2)
    edited = layer_edited(HUNTING_LAYER)
    features = query_layer(HUNTING_LAYER, near=near, radius_km=radius, geometry=near is not None)
    if features and "HuntStatus" in features[0]["attributes"]:
        unknown = {f["attributes"].get("HuntStatus") for f in features} - {"Permitted", "Restricted", "Prohibited", None}
        if unknown:
            raise LayerError(f"{HUNTING_LAYER}: new hunting status values: {', '.join(map(str, unknown))}", 6)
    inside = covering(HUNTING_LAYER, features, near)
    records = [normalize_hunting(feature, near, inside) for feature in features]
    if args.query:
        records = [r for r in records if matches(args.query, r["name"], r["permit_area"])]
    if args.status:
        records = [r for r in records if r["hunting_status"].lower() == args.status]
    warnings = [
        "DOC: you must get a hunting permit first. 'Permitted' means a permit area, not open access",
        f"Conditions often say only 'Refer to DOC website', and many records were last changed years ago. Read the area's DOC page and {HUNTING_PAGE}",
        "Check `pesticides` for the same place before taking game or dogs",
    ]
    if not records:
        warnings.append("No matching area in DOC's layer. This does not show that hunting is allowed or banned there")
    result = _finish(records, args.limit, _meta(layer_url(HUNTING_LAYER), edited, areas_checked=len(features), warnings=warnings))
    _locate(result["results"], lambda r: HUNTING_LAYER)
    same_edition({HUNTING_LAYER: edited})
    return result


# --- text output ----------------------------------------------------------

def _print_footer(meta: dict[str, Any]) -> None:
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    for url in meta.get("source_urls") or [meta["source_url"]]:
        print(f"Source: {url}")
    print(f"DOC data edited {meta.get('latest_data')}; retrieved {meta['retrieved_at']}")


def _where(record: dict[str, Any]) -> str:
    out = ""
    if "distance_km" in record:
        out += "distance unknown" if record["distance_km"] is None else f"{record['distance_km']} km away"
    if "latitude" in record:
        out += f"{' | ' if out else ''}{record['latitude']},{record['longitude']}"
    return out


def print_places(data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"DOC places: {meta['returned']} of {meta['total_matches']} matches")
    for r in data["results"]:
        print(f"\n{r['name']} [{r['type']}: {r['category']}] {r['status'].upper()}")
        bits = [_where(r)]
        if r["type"] == "hut":
            bits.append(f"{r['bunks'] if r['bunks'] is not None else 'unstated number of'} bunks")
        if r["type"] == "campsite":
            bits.append(f"sites: {r['unpowered_sites']} unpowered, {r['powered_sites']} powered")
        if r["type"] == "track":
            bits += [r["walking_duration"] or "duration not stated", r["track_type"] or ""]
        if r["type"] != "hut":
            bits.append(f"dogs: {r['dogs']}")
        print("  " + " | ".join(bit for bit in bits if bit))
        if r.get("facilities"):
            print("  " + ", ".join(r["facilities"]))
    _print_footer(meta)


def print_pesticides(data: dict[str, Any]) -> None:
    meta = data["meta"]
    if meta["finding"] == "none_listed":
        print("NONE LISTED - NOT AN ALL-CLEAR")
        print(meta["finding_meaning"])
    else:
        print(f"DOC pesticide blocks: {meta['returned']} of {meta['total_matches']} matches")
    for r in data["results"]:
        name = f"{r['pesticide']} ({r['common_name']})" if r["common_name"] else r["pesticide"]
        print(f"\n{r['block']} [{r['status'].upper()}] {name}, {r['method']}")
        print(f"  {_where(r)}")
        print(f"  start {r['start_date']} | finish {r['finish_date']} | caution period {r['caution_period']} months | lead: {r['lead_agency']}")
        print(f"  {r['status_meaning']}")
    _print_footer(meta)


def print_hunting(data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"DOC hunting areas: {meta['returned']} of {meta['total_matches']} matches")
    for r in data["results"]:
        print(f"\n{r['name']} [{r['block_type']}] hunting: {r['hunting_status']}")
        print(f"  {_where(r)} | dates: {r['date_conditions']} | dogs: {r['dog_conditions']}")
        print(f"  {r['doc_page']} (record last changed {r['record_modified']})")
    _print_footer(meta)
