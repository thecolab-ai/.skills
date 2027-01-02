"""Read public ArcGIS layers and answer in the repository's result envelope (stdlib only)."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

MAX_ROWS = 10_000
BATCH = 400  # IDs in one request, to keep addresses short
TIMEOUT = 20
ADDRESSES = "https://gis.ccc.govt.nz/server/rest/services/OpenData/Property/FeatureServer/3"
CHRISTCHURCH = (172.35, -43.95, 173.20, -43.35)  # west, south, east, north of the council's area
SUFFIXES = dict(av="avenue", ave="avenue", cl="close", cres="crescent", ct="court", dr="drive", hwy="highway",
                ln="lane", pde="parade", pl="place", qy="quay", rd="road", sq="square", st="street", tce="terrace")

PLAIN_WORDS = {*SUFFIXES.values(), *"""access bay boulevard brae common courts cove dell east extension gardens gate glen green grove heights
    island loop mall mews north park path rest reserve rise route row rue south spur track view walk way west""".split()}


class InvalidInput(ValueError):
    """The question cannot be answered as asked (exit 2)."""


class SourceError(Exception):
    """The service answered with an error of its own."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


class Parser(argparse.ArgumentParser):
    def __init__(self, **options):
        super().__init__(**{"allow_abbrev": False, **options})

    def error(self, message):
        raise InvalidInput(message)


@dataclass
class Layer:
    """One layer: where it is, what its columns mean and what a usable record needs."""

    url: str
    publisher: str
    key: str
    columns: dict  # output name -> (source column, kind)
    page: str
    licence: str = "CC BY 4.0"
    required: tuple = ()
    changed: str | None = None  # the column that dates the data
    changed_means: str = "newest record edit in the layer"
    stale_days: int | None = None


@dataclass
class Found:
    rows: list
    url: str
    total: int
    skipped: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    repeated: int = 0


@dataclass
class Area:
    params: dict
    centre: tuple | None
    about: dict


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def fold(value) -> str:
    """Text for comparing: case, macrons, apostrophes and punctuation do not matter."""
    text = unicodedata.normalize("NFKD", re.sub("['\u2018\u2019\u02bb`]", "", str(value or "")))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]|_", " ", text.casefold()).split())


def quoted(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


# ---- asking ----------------------------------------------------------------------------------

def call(url: str, params: dict) -> tuple[dict, str]:
    address = f"{url}/query?{urlencode({'f': 'json', **params})}"
    data = nzfetch.fetch_json(address, allowed_hosts={urlsplit(url).hostname}, timeout=TIMEOUT,
                              max_bytes=30_000_000, same_page=True)
    if not isinstance(data, dict):
        raise ValueError("the service did not send a JSON object")
    if "error" in data:
        problem = data["error"] if isinstance(data["error"], dict) else {}
        code = problem.get("code")
        details = " ".join(str(d) for d in problem.get("details") or [])
        exit_code = 4 if code in (401, 403, 429, 498, 499) else 5 if isinstance(code, int) and code >= 500 else 6
        raise SourceError(exit_code, f"the map service refused the query: {code} {problem.get('message')} {details}".strip())
    return data, address


def features_of(data: dict, wanted: set) -> list:
    features, names = data.get("features"), data.get("fields")
    if features == [] and names is None:  # how these servers say that nothing matches
        return []
    if not isinstance(features, list) or not isinstance(names, list):
        raise ValueError("the reply has no record list, so an empty answer cannot be trusted")
    missing = wanted - {f.get("name") for f in names if isinstance(f, dict)}
    if missing:
        raise ValueError(f"columns missing from the source: {', '.join(sorted(missing))}")
    return features


def distinct(url: str, column: str) -> list[str]:
    """Every value the source uses in a text column."""
    data, _ = call(url, {"where": "1=1", "outFields": column, "returnDistinctValues": "true",
                         "returnGeometry": "false", "orderByFields": column})
    values = [f["attributes"][column] for f in features_of(data, {column})]
    if not values or data.get("exceededTransferLimit"):
        raise ValueError(f"cannot list the values of {column}")
    return [v for v in values if isinstance(v, str) and v.strip()]


def choose(wanted: str, values, what: str, *, exact_only: bool = False) -> list[str]:
    """The published values a filter means: the exact one, or else all that contain it. None is an error."""
    values = sorted(set(values))
    exact = [v for v in values if fold(v) == fold(wanted)]
    chosen = exact or [v for v in values if fold(wanted) and fold(wanted) in fold(v) and not exact_only]
    if not chosen:
        raise InvalidInput(f"unknown {what} {wanted!r}. Published values: {'; '.join(v.strip() for v in values)}")
    return chosen


def read(layer: Layer, *, where: str = "1=1", area: Area | None = None, shapes: bool = True) -> Found:
    """Every matching record. The source lists the matching IDs first and each of them must then arrive.

    Paging is not used here: with a map filter these servers cut the page before they apply the exact distance,
    so pages lose records without saying so.
    """
    base = {"where": where, **(area.params if area else {})}
    listing = call(layer.url, {**base, "returnIdsOnly": "true"})[0]
    if "objectIds" not in listing or listing.get("exceededTransferLimit"):
        raise ValueError("the source did not list its records")
    ids = listing["objectIds"] or []
    if not isinstance(ids, list) or any(type(i) is not int for i in ids):
        raise ValueError("the source's list of records is not usable")
    repeated, ids = repeats(ids), sorted(set(ids))
    if not ids and base == {"where": "1=1"}:
        raise ValueError("the source's layer is empty")
    if len(ids) > MAX_ROWS:
        raise InvalidInput(f"{len(ids)} records match, more than the {MAX_ROWS} this tool reads. Narrow the area, period or filter")
    ask = asked(layer, shapes)
    data, address = call(layer.url, {**base, **ask, "orderByFields": layer.key})
    records = features_of(data, set(ask["outFields"].split(",")))
    left = sorted(set(ids) - {key_of(r, layer) for r in records})
    for start in range(0, len(left), BATCH):
        batch = left[start:start + BATCH]
        data, _ = call(layer.url, {**ask, "where": "1=1", "objectIds": ",".join(map(str, batch))})
        records += features_of(data, set(ask["outFields"].split(",")))
    if {key_of(r, layer) for r in records} - set(ids) - {None}:
        raise ValueError("the records do not match the requested ID list")
    found = tidy(records, layer, area, address, len(ids), len(ids))
    found.repeated = repeated
    return found


def read_page(layer: Layer, *, where: str, order: str, limit: int, offset: int, shapes: bool = True) -> Found:
    """One page of a long list, counted by the source. Only for questions without a map filter: see read()."""
    total = call(layer.url, {"where": where, "returnCountOnly": "true"})[0].get("count")
    if type(total) is not int or total < 0:
        raise ValueError("the source did not count its records")
    ask = asked(layer, shapes)
    data, address = call(layer.url, {**ask, "where": where, "orderByFields": f"{order},{layer.key}",
                                     "resultOffset": offset, "resultRecordCount": limit})
    records = features_of(data, set(ask["outFields"].split(",")))
    repeated = repeats([key_of(r, layer) for r in records])
    found = tidy(records, layer, None, address, total, min(limit, max(0, total - offset)) - repeated)
    found.repeated = repeated
    return found


def repeats(keys: list) -> int:
    """How many records come a second time. Some of these layers hold the same record twice, word for word."""
    keys = [k for k in keys if k is not None]
    return len(keys) - len(set(keys))


def asked(layer: Layer, shapes: bool) -> dict:
    wanted = {source for source, _ in layer.columns.values()} | {layer.key}
    return {"outFields": ",".join(sorted(wanted)), "returnGeometry": str(shapes).lower(),
            **({"outSR": 4326, "geometryPrecision": 6} if shapes else {})}


def key_of(record, layer: Layer):
    attributes = record.get("attributes") if isinstance(record, dict) else None
    return attributes.get(layer.key) if isinstance(attributes, dict) else None


def tidy(records: list, layer: Layer, area: Area | None, address: str, total: int, expected: int) -> Found:
    if expected and not records:
        raise ValueError(f"the source counted {expected} records and sent none")
    found, seen = Found([], address, total), set()
    for record in records:
        key = key_of(record, layer)
        if key is not None and key in seen:
            continue
        seen.add(key)
        try:
            found.rows.append(clean(record, layer, area))
        except (ValueError, KeyError, TypeError, AttributeError):
            found.skipped.append(key)
    if records and not found.rows:
        raise ValueError(f"none of the {len(records)} records could be read")
    if found.skipped:
        found.warnings.append(f"{len(found.skipped)} unreadable records left out, {layer.key}: "
                              + ", ".join(str(k) for k in found.skipped[:20]))
    if len(found.rows) + len(found.skipped) < expected:
        found.warnings.append(f"The source counted {expected} records and sent {len(found.rows) + len(found.skipped)}")
    return found


def newest(layer: Layer) -> str | None:
    """The newest believable date in the layer. Future dates are data-entry errors, so they do not count."""
    if not layer.changed:
        return None
    data, _ = call(layer.url, {"where": f"{layer.changed} IS NOT NULL", "outFields": layer.changed,
                               "returnGeometry": "false", "orderByFields": f"{layer.changed} DESC", "resultRecordCount": 20})
    for record in features_of(data, {layer.changed}):
        try:
            return value(record["attributes"][layer.changed], "past_time")
        except ValueError:
            continue
    return None


# ---- one record ------------------------------------------------------------------------------

def moment(raw) -> datetime | None:
    """Epoch milliseconds as New Zealand time. Dates up to 1900 are the councils' placeholder for unknown."""
    if raw is None:
        return None
    if type(raw) not in (int, float) or not math.isfinite(raw):
        raise ValueError("not a date")
    when = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=raw)
    return None if when.year <= 1900 else when.astimezone(NZ)


def value(raw, kind: str):
    if raw is None:
        return None
    if kind == "text":
        if not isinstance(raw, str):
            raise ValueError("not text")
        return raw.strip() or None
    if kind in ("count", "amount"):
        if type(raw) not in (int, float) or not math.isfinite(raw) or raw < 0 or (kind == "count" and raw != int(raw)):
            raise ValueError("not a usable number")
        return int(raw) if kind == "count" else raw
    if kind in ("day", "time", "past_day", "past_time"):
        when = moment(raw)
        if when and kind.startswith("past_") and when > utcnow() + timedelta(hours=1):
            raise ValueError("in the future")
        return when and (when.date().isoformat() if kind.endswith("day") else when.isoformat(timespec="seconds"))
    raise AssertionError(kind)


def clean(record: dict, layer: Layer, area: Area | None) -> dict:
    """One tidy row. A bad optional value becomes null and is named in source_errors; a bad required one raises."""
    attributes, row, errors = record["attributes"], {}, {}
    if type(attributes[layer.key]) is not int:
        raise ValueError("no usable ID")
    for name, (source, kind) in layer.columns.items():
        try:
            row[name] = value(attributes.get(source), kind)
        except (ValueError, OverflowError):
            if name in layer.required:
                raise
            row[name] = None
            errors[name] = str(attributes[source])[:80]
    for name in layer.required:
        if row[name] is None:
            raise ValueError(f"no {name}")
    shape = record.get("geometry")
    if shape is not None:
        try:
            row.update(place(shape, area.centre if area else None))
            row["_shape"] = shape
        except (ValueError, KeyError, TypeError, IndexError):
            errors["location"] = "unusable coordinates"
    if errors:
        row["source_errors"] = errors
    return row


def parts(shape: dict) -> list:
    """The shape as lists of [lon, lat] points."""
    lines = [[[shape["x"], shape["y"]]]] if "x" in shape else shape["paths"] if "paths" in shape else shape["rings"]
    if not lines or not all(math.isfinite(n) for line in lines for p in line for n in p[:2]):
        raise ValueError("empty or broken shape")
    if not all(-180 <= p[0] <= 180 and -90 <= p[1] <= 90 for line in lines for p in line):
        raise ValueError("not degrees")
    return lines


def place(shape: dict, centre: tuple | None) -> dict:
    lines = parts(shape)
    points = [p for line in lines for p in line]
    names = ("latitude", "longitude") if "x" in shape else ("centre_latitude", "centre_longitude")
    out = {names[0]: round((min(p[1] for p in points) + max(p[1] for p in points)) / 2, 6),
           names[1]: round((min(p[0] for p in points) + max(p[0] for p in points)) / 2, 6)}
    if centre:
        out["distance_m"] = round(distance(shape, *centre))
    return out


def distance(shape: dict, lat: float, lon: float) -> float:
    """Metres from a point to the nearest part of a shape, 0 inside an area. Flat-earth, good for a few kilometres."""
    east = 111_320 * math.cos(math.radians(lat))
    best, inside = math.inf, False
    for line in parts(shape):
        flat = [((p[0] - lon) * east, (p[1] - lat) * 111_100) for p in line]
        for (ax, ay), (bx, by) in zip(flat, flat[1:] or flat):
            length = (bx - ax) ** 2 + (by - ay) ** 2
            t = 0 if not length else max(0, min(1, -(ax * (bx - ax) + ay * (by - ay)) / length))
            best = min(best, math.hypot(ax + t * (bx - ax), ay + t * (by - ay)))
            if "rings" in shape and (ay > 0) != (by > 0) and ax + (bx - ax) * -ay / (by - ay) > 0:
                inside = not inside
    return 0 if inside else best


def geojson(shape: dict | None) -> dict | None:
    if not shape:
        return None
    lines = parts(shape)
    if "x" in shape:
        return {"type": "Point", "coordinates": lines[0][0]}
    if "paths" in shape:
        return {"type": "MultiLineString", "coordinates": lines}
    areas = []
    for ring in lines:  # ArcGIS outer rings run clockwise and holes anticlockwise; GeoJSON is the other way round
        clockwise = sum((b[0] - a[0]) * (b[1] + a[1]) for a, b in zip(ring, ring[1:])) > 0
        if clockwise or not areas:
            areas.append([ring[::-1] if clockwise else ring])
        else:
            home = next((a for a in areas if distance({"rings": [a[0]]}, ring[0][1], ring[0][0]) == 0), areas[-1])
            home.append(ring[::-1])
    return {"type": "MultiPolygon", "coordinates": areas}


# ---- where -----------------------------------------------------------------------------------

def add_place(parser, *, radius: int, address: bool = True, geo: bool = True) -> None:
    if geo:
        add_spatial_arguments(parser)
    else:
        from provenance import parse_bbox
        parser.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat", help="WGS84 box")
    if address:
        parser.add_argument("--address", help='Christchurch street address to search around, such as "53 Hereford Street"')
    parser.add_argument("--lat", type=float, help="latitude to search around, WGS84")
    parser.add_argument("--lon", type=float, help="longitude to search around, WGS84")
    parser.add_argument("--radius", type=int, help=f"metres from the address or point (default {radius})")
    parser.set_defaults(default_radius=radius)


def where_from(args, bounds: tuple = CHRISTCHURCH, *, max_radius: int = 5000, min_radius: int = 1) -> Area | None:
    west, south, east, north = bounds
    address = getattr(args, "address", None)
    if (args.lat is None) != (args.lon is None):
        raise InvalidInput("give --lat and --lon together")
    if sum(x is not None for x in (args.bbox, args.lat, address)) > 1:
        raise InvalidInput("use only one of --address, --lat with --lon, or --bbox")
    if args.radius is not None and args.lat is None and not address:
        raise InvalidInput("--radius needs --address, or --lat and --lon")
    if args.bbox:
        a, b, c, d = args.bbox
        if c < west or a > east or d < south or b > north:
            raise InvalidInput(f"that box is outside the area this source covers ({west},{south},{east},{north})")
        return Area({"geometry": f"{a},{b},{c},{d}", "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                     "spatialRel": "esriSpatialRelIntersects"}, None, {"bbox": [a, b, c, d]})
    if args.lat is None and not address:
        return None
    radius = args.default_radius if args.radius is None else args.radius
    if not min_radius <= radius <= max_radius:
        raise InvalidInput(f"--radius must be {min_radius} to {max_radius} metres")
    about = {}
    lat, lon = args.lat, args.lon
    if address:
        lat, lon, about["matched_address"] = locate(address)
    if not (math.isfinite(lat) and math.isfinite(lon) and south <= lat <= north and west <= lon <= east):
        raise InvalidInput(f"{lat}, {lon} is outside the area this source covers (latitude {south} to {north}, "
                           f"longitude {west} to {east}). An empty answer there would mean nothing")
    about.update(latitude=lat, longitude=lon, radius_m=radius)
    return Area({"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "distance": radius,
                 "units": "esriSRUnit_Meter", "spatialRel": "esriSpatialRelIntersects"}, (lat, lon), about)


def road_words(name: str) -> str:
    words = fold(name).split()
    if len(words) > 1:
        words[-1] = SUFFIXES.get(words[-1], words[-1])
    return " ".join(words)


def like(name: str) -> str:
    """A LIKE pattern that finds a folded road or place name by its longest word that is not Street, Road or the like.

    An underscore also matches a vowel with a macron, and each % allows an apostrophe, as in O'Neill or Regent's.
    """
    words = name.upper().split()
    word = max([w for w in words if w.lower() not in PLAIN_WORDS] or words[:1], key=len)
    word = word[0] + "%" + (word[1:-1] + "%S" if word.endswith("S") and len(word) > 2 else word[1:])
    return quoted("%" + re.sub("[AEIOU]", "_", word) + "%")


def locate(address: str) -> tuple[float, float, str]:
    """A Christchurch street address as coordinates, from the council's own address layer."""
    street, _, rest = address.partition(",")
    match = re.fullmatch(r"(?:(?:flat|unit)\s+)?(?:\w+\s*/\s*)?(\d+)\s*([a-z]?)\s+(\D*[^\W\d]\D*)", street.strip(), re.I)
    if not match:
        raise InvalidInput('write --address as a number and street, with a suburb if needed, such as "53 Hereford Street, Central City"')
    number, letter, road = match.groups()
    suburb = re.sub(r"\d+", "", rest.partition(",")[0]).strip()
    wanted = road_words(road)
    data, _ = call(ADDRESSES, {"where": f"StreetNumberDigit={int(number)} AND UPPER(RoadName) LIKE {like(wanted)}",
                               "outFields": "StreetAddress,StreetNumberAlphaNumeric,RoadNamePrefix,RoadName,RoadNameSuffix,LocalityName",
                               "returnGeometry": "true", "outSR": 4326, "resultRecordCount": 2000})
    hits, elsewhere = {}, set()
    for record in features_of(data, {"StreetAddress", "RoadName", "LocalityName", "StreetNumberAlphaNumeric"}):
        a, g = record["attributes"], record.get("geometry") or {}
        names = [" ".join(str(a.get(k) or "") for k in keys) for keys in
                 (("RoadNamePrefix", "RoadName", "RoadNameSuffix"), ("RoadName", "RoadNameSuffix"), ("RoadName",))]
        if wanted not in map(road_words, names) or not all(isinstance(g.get(k), (int, float)) for k in "xy"):
            continue
        if letter and not fold(a["StreetNumberAlphaNumeric"]).endswith(f"{int(number)}{letter.lower()}"):
            continue
        if suburb and fold(suburb) != "christchurch" and fold(suburb) != fold(a["LocalityName"]):
            elsewhere.add(f"{a['StreetAddress']}, {a['LocalityName']}")
            continue
        plain = str(a["StreetNumberAlphaNumeric"]).strip() == number
        hits.setdefault((road_words(names[0]), a["LocalityName"]), []).append((not plain, a["StreetAddress"], g["y"], g["x"]))
    if not hits:
        near = f" It does have {'; '.join(sorted(elsewhere)[:5])}." if elsewhere else ""
        raise InvalidInput(f"{address!r} is not in the council's Christchurch address list. Check the number, street and suburb.{near}")
    if len(hits) > 1:
        options = "; ".join(sorted(f"{min(v)[1]}, {suburb or 'no suburb'}" for (_, suburb), v in hits.items()))
        raise InvalidInput(f"{address!r} matches several places: {options}. Add the suburb after a comma")
    (_, suburb), found = next(iter(hits.items()))
    _, street, lat, lon = min(found)
    return round(lat, 6), round(lon, 6), f"{street}, {suburb}"


# ---- answering -------------------------------------------------------------------------------

def add_paging(parser, *, limit: int = 20, most: int = 200) -> None:
    parser.add_argument("--limit", type=int, default=limit, help=f"records per page, 1 to {most} (default {limit})")
    parser.add_argument("--page", type=int, default=1, help="page of the results, from 1")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.set_defaults(most=most)


def check_paging(args) -> int:
    if not 1 <= args.limit <= args.most or args.page < 1:
        raise InvalidInput(f"--limit must be 1 to {args.most} and --page 1 or more")
    return (args.page - 1) * args.limit


def answer(args, layer: Layer, found: Found, rows: list, *, total: int | None = None, latest: str | None = None,
           area: Area | None = None, notes=(), extra: dict | None = None) -> dict:
    """The envelope for one page. Give total when rows are already one page of a longer list at the source."""
    offset = check_paging(args)
    paged_at_source = total is not None
    total = total if paged_at_source else len(rows)
    if offset and offset >= total:
        raise InvalidInput(f"page {args.page} is past the last of {total} matching records")
    shown = rows if paged_at_source else rows[offset:offset + args.limit]
    more = offset + args.limit < total
    warnings = list(found.warnings)
    if layer.changed and latest is None:
        warnings.append("The source gives no usable date for this layer, so its age is unknown")
    if layer.stale_days and latest and utcnow() - datetime.fromisoformat(latest) > timedelta(days=layer.stale_days):
        warnings.append(f"STALE: nothing in this layer is newer than {latest}, so recent changes may be missing")
    if any("source_errors" in r for r in shown):
        warnings.append("Some published values were unusable. They are null here and listed in source_errors")
    partial = bool(found.warnings)
    meta = provenance(found.url, layer.publisher, licence=layer.licence, latest_data=latest)
    meta.update(dataset_page=layer.page, time_zone="Pacific/Auckland")
    if latest:
        meta["latest_data_means"] = layer.changed_means
    if area:
        meta["search_area"] = area.about
    meta.update(total_matching=total, returned=len(shown), page=args.page, has_more=more, partial=partial,
                complete=not more and args.page == 1 and not partial, skipped_count=len(found.skipped),
                **({"repeated_records_merged": found.repeated} if found.repeated else {}), **(extra or {}), warnings=warnings, notes=list(notes))
    if getattr(args, "format", "json") == "geojson":
        return geojson_envelope([{"type": "Feature", "geometry": geojson(r.get("_shape")) if "source_errors" not in r
                                  or "location" not in r["source_errors"] else None,
                                  "properties": {k: v for k, v in r.items() if k != "_shape"}} for r in shown], meta)
    return result_envelope([{k: v for k, v in r.items() if k != "_shape"} for r in shown], meta)


def nearest(rows: list) -> list:
    return sorted(rows, key=lambda r: r.get("distance_m", math.inf))


def show(data: dict, headline) -> None:
    meta = data["meta"]
    print(f"{meta['publisher']} | {meta['dataset_page']} | {meta['licence']}")
    print(f"Retrieved {meta['retrieved_at']} | data to {meta.get('latest_data', 'unknown date')} ({meta['time_zone']})")
    if meta.get("search_area"):
        print("Search area:", ", ".join(f"{k} {v}" for k, v in meta["search_area"].items()))
    print(f"{meta['total_matching']} matching, {meta['returned']} shown, page {meta['page']}"
          + (f" (more: --page {meta['page'] + 1})" if meta["has_more"] else "") + (" | PARTIAL" if meta["partial"] else ""))
    for line in meta["warnings"]:
        print("Warning:", line)
    for row in data["results"]:
        title = headline(row)
        print(f"\n{title}")
        for name, item in row.items():
            if item is not None and not (isinstance(item, str) and item in title):
                print(f"  {name.replace('_', ' ')}: {item}")
    if not data["results"]:
        print("\nNo matching records.", meta.get("no_match", ""))
    for line in meta["notes"]:
        print("\nNote:", line)


def run(argv, layer: Layer, parser: Parser, handle, headline) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta = lambda: provenance(layer.url, layer.publisher, licence=layer.licence)  # noqa: E731
    try:
        data = handle(cli_args.parse(parser, argv))
    except InvalidInput as exc:
        data = error_envelope(2, str(exc), meta())
    except SourceError as exc:
        data = error_envelope(exc.code, ("network error: " if exc.code != 6 else "") + str(exc), meta(),
                              retry_after=nzfetch.wait_with(exc.code))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"network error: {exc}" if code != 6 else f"unexpected reply: {exc}", meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        data = error_envelope(6, f"cannot verify the source's reply: {exc}", meta(), retry_after=nzfetch.wait_with(6))
    code = data.get("error", {}).get("code", 0)
    try:
        return output(argv, data, code, headline)
    except BrokenPipeError:  # the reader, such as head, had seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return code


def output(argv, data: dict, code: int, headline) -> int:
    machine = "--json" in argv or any(a.startswith("--format=") for a in argv) or "--format" in argv
    if machine:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))
    elif code:
        print(f"error: {data['error']['message']}", file=sys.stderr)
    else:
        show(data, headline)
    sys.stdout.flush()
    return code
