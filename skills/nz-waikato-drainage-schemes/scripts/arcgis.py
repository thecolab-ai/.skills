#!/usr/bin/env python3
"""Small, bounded, read-only lookups on public ArcGIS layers (standard library only).

One bad record is skipped, counted and named. A failed, blocked or changed source raises.
An empty answer is only given after the source itself has counted zero matches.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import source_failures  # noqa: E402
from nztime import NZ  # noqa: E402

LONG_URL = 1900
TIMEOUT = 20
PAGE = 1000
MAX_LIMIT = 500
WGS84 = 4326
GEOMETRY = {"point": {"esriGeometryPoint"}, "line": {"esriGeometryPolyline"}, "polygon": {"esriGeometryPolygon"},
            "ends": {"esriGeometryMultipoint"}}
BAD_REPLY = (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, OSError)


class InputError(ValueError):
    """The question cannot be asked as it was put."""


class SourceChanged(ValueError):
    """The source answered, but not in the form this skill was built for."""


@dataclass(frozen=True)
class Layer:
    key: str
    title: str
    url: str
    publisher: str
    licence: str
    geometry: str
    required: tuple[str, ...]
    optional: tuple[str, ...] = ()
    oid: str = "OBJECTID"
    stale_after_days: int | None = None
    by_ids: bool = False  # for a server whose pages cannot be trusted: list the matching ids, then ask for those records
    edit_note: str = "when the publisher last edited the layer, not when each record was checked"


@dataclass
class Info:
    layer: Layer
    edited: datetime | None
    domains: dict[str, dict[Any, str]]
    fields: tuple[str, ...]
    notes: list[str]


@dataclass
class Found:
    """What one layer returned for one question."""
    info: Info
    rows: list[dict[str, Any]] = field(default_factory=list)
    geometries: list[Any] = field(default_factory=list)
    total: int = 0
    offset: int = 0
    skipped: list[dict[str, Any]] = field(default_factory=list)
    missing: int = 0
    query_url: str | None = None
    notes: list[str] = field(default_factory=list)
    next_offset: int | None = None

    @property
    def partial(self) -> bool:
        return bool(self.skipped or self.missing or self.next_offset is not None)


# --- asking -----------------------------------------------------------------------------------------------------------

def fetch(url: str, params: dict[str, Any]) -> dict[str, Any]:
    asked = urlencode(params)
    long = len(url) + len(asked) >= LONG_URL  # ArcGIS answers 404 to a very long address, and takes the same question as a form
    how = {"data": asked.encode(), "headers": {"Content-Type": "application/x-www-form-urlencoded"}} if long else {}
    try:
        body, _, _ = nzfetch.fetch_bytes(url if long else f"{url}?{asked}", accept="application/json,*/*", expect_json=True,
                                         same_page=True, allowed_hosts={urlsplit(url).hostname}, timeout=TIMEOUT, **how)
    except nzfetch.WrongPage as exc:
        raise SourceChanged(f"the source redirected the question elsewhere: {exc}") from exc
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError as exc:
        raise SourceChanged(f"the source did not return JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SourceChanged("the source did not return a JSON object")
    if "error" in data:
        error = data["error"] if isinstance(data["error"], dict) else {}
        code, message = error.get("code"), str(error.get("message") or "no message")[:200]
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code}): {message}")
        if isinstance(code, int) and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code}): {message}")
        raise SourceChanged(f"ArcGIS rejected the query ({code}): {message}")
    return data


def describe(layer: Layer) -> Info:
    """Check that the layer still has the fields this skill reads, and when it was last edited."""
    data = fetch(layer.url, {"f": "json"})
    listed = data.get("fields")
    if not isinstance(listed, list) or data.get("geometryType") not in GEOMETRY[layer.geometry]:
        raise SourceChanged(f"{layer.title}: the layer is no longer the expected {layer.geometry} layer")
    fields = {f["name"]: f for f in listed if isinstance(f, dict) and isinstance(f.get("name"), str)}
    lost = [name for name in (layer.oid, *layer.required) if name not in fields]
    if lost:
        raise SourceChanged(f"{layer.title}: the source no longer publishes {', '.join(lost)}")
    notes = []
    gone = [name for name in layer.optional if name not in fields]
    if gone:
        notes.append(f"The source no longer publishes {', '.join(gone)}. Those values are missing here, not blank at the source.")
    domains = {}
    for name in (*layer.required, *layer.optional):
        coded = ((fields.get(name) or {}).get("domain") or {}).get("codedValues")
        if isinstance(coded, list):
            domains[name] = {c["code"]: c["name"] for c in coded if isinstance(c, dict) and "code" in c and "name" in c}
    edited = None
    stamp = (data.get("editingInfo") or {}).get("dataLastEditDate") or (data.get("editingInfo") or {}).get("lastEditDate")
    if stamp is not None:
        edited = moment(stamp)
        age = datetime.now(timezone.utc) - edited
        if age < timedelta(days=-1):
            raise SourceChanged(f"{layer.title}: the layer says it was edited in the future ({edited.isoformat()})")
        if layer.stale_after_days and age > timedelta(days=layer.stale_after_days):
            notes.append(f"Possibly out of date: {layer.title} was last edited {age.days} days ago, longer than its usual update gap.")
    usable = tuple(name for name in (layer.oid, *layer.required, *layer.optional) if name in fields)
    return Info(layer, edited, domains, tuple(dict.fromkeys(usable)), notes)


def count(layer: Layer, where: str, spatial: dict[str, Any]) -> int:
    data = fetch(layer.url + "/query", {"where": where, **spatial, "returnCountOnly": "true", "f": "json"})
    total = data.get("count")
    if type(total) is not int or total < 0:
        raise SourceChanged(f"{layer.title}: the source did not give a match count")
    return total


def record_ids(layer: Layer, where: str, spatial: dict[str, Any]) -> list[int]:
    """Every matching record id. Some servers cut a page before they test the area, so their pages overlap and leave gaps."""
    ids = fetch(layer.url + "/query", {"where": where, **spatial, "returnIdsOnly": "true", "f": "json"}).get("objectIds")
    if not isinstance(ids, list) or not all(type(i) is int for i in ids) or len(set(ids)) != len(ids):
        raise SourceChanged(f"{layer.title}: the source did not give a list of record ids")
    return sorted(ids)


def select(info: Info, parse: Callable[["Record"], dict[str, Any]], *, where: str = "1=1",
           spatial: dict[str, Any] | None = None, order: str = "", limit: int = PAGE, offset: int = 0,
           geojson: bool = False, box: bool = False) -> Found:
    """The records of one layer that match, in a fixed order, checked against the source's own count.

    `box` asks for lines simplified to about 10 metres, enough to say where each one is.
    """
    layer, spatial = info.layer, spatial or {}
    found = Found(info, offset=offset, notes=list(info.notes))
    found.total = count(layer, where, spatial)
    order = ",".join(name for name in order.split(",") if name in info.fields)
    points = layer.geometry == "point"
    params: dict[str, Any] = {"where": where, **spatial, "outFields": ",".join(info.fields),
                              "returnGeometry": "true" if points or geojson or box else "false", "outSR": WGS84,
                              "orderByFields": f"{order},{layer.oid}" if order else layer.oid,
                              "f": "geojson" if geojson else "json"}
    if box and not geojson:
        params.update(maxAllowableOffset="0.0001", geometryPrecision=6)
    paging = {} if layer.by_ids else {"resultOffset": offset, "resultRecordCount": min(limit, PAGE)}
    link = layer.url + "/query?" + urlencode({**params, **paging})
    found.query_url = link if len(link) < LONG_URL else None  # a longer link would not open
    if not found.total:
        return found
    if offset >= found.total:
        raise InputError(f"--offset {offset} is past the last of {found.total} matches")
    ids = record_ids(layer, where, spatial) if layer.by_ids else []
    if layer.by_ids:
        found.total = max(found.total, len(ids))
    wanted, seen, got, at = min(limit, found.total - offset), set(), 0, 0
    while at < wanted:
        size = min(wanted - at, PAGE)
        if layer.by_ids:
            chosen = ids[offset + at:offset + at + size]
            if not chosen:
                break
            asked = {k: v for k, v in params.items() if k not in ("where", *spatial)}
            page = fetch(layer.url + "/query", {**asked, "objectIds": ",".join(map(str, chosen)), "orderByFields": layer.oid})
        else:
            page = fetch(layer.url + "/query", {**params, "resultOffset": offset + at, "resultRecordCount": size})
        features = page.get("features")
        if not isinstance(features, list):
            raise SourceChanged(f"{layer.title}: the reply has no list of records")
        if len(features) > size or (page.get("exceededTransferLimit") and offset + at + len(features) >= found.total):
            raise SourceChanged(f"{layer.title}: the page contradicts the requested size or source count")
        if not features:
            break
        for feature in features[:size]:
            record = Record(feature, info, geojson)
            if record.oid is not None and record.oid in seen:
                raise SourceChanged(f"{layer.title}: the source repeated record {record.oid} while paging")
            seen.add(record.oid)
            try:
                row = parse(record)
            except BAD_REPLY as exc:
                reason = f"no {exc.args[0]}" if isinstance(exc, KeyError) else str(exc)
                found.skipped.append({"source_id": record.oid, "reason": reason[:160]})
                continue
            if record.issues:
                row["issues"] = record.issues
            found.rows.append(row)
            found.geometries.append(record.geometry)
        got += len(features[:size])
        at += size if layer.by_ids else len(features[:size])
    found.missing = wanted - got
    found.next_offset = offset + wanted if offset + wanted < found.total else None
    if not found.rows:
        why = f"; first problem: {found.skipped[0]['reason']}" if found.skipped else ""
        raise SourceChanged(f"{layer.title}: the source counts {found.total} matches but none could be read{why}")
    return found


def sift(found: Found, test: Callable[[dict[str, Any]], bool], limit: int, offset: int = 0) -> Found:
    """Keep the matching records of a small layer that was read whole, then cut one page of them."""
    if found.next_offset is not None:
        raise SourceChanged(f"{found.info.layer.title}: the layer has grown to {found.total} records, more than this skill reads")
    kept = [(r, g) for r, g in zip(found.rows, found.geometries) if test(r)]
    found.total, found.offset = len(kept), offset
    if offset and offset >= len(kept):
        raise InputError(f"--offset {offset} is past the last of {len(kept)} matches")
    found.next_offset = offset + limit if offset + limit < len(kept) else None
    page = kept[offset:offset + limit]
    found.rows, found.geometries = [r for r, _ in page], [g for _, g in page]
    return found


def distinct(layer: Layer, name: str, where: str = "1=1", spatial: dict[str, Any] | None = None,
             cap: int = 2000) -> tuple[list[Any], bool]:
    """Every different value of a field, and whether that list is whole."""
    data = fetch(layer.url + "/query", {"where": where, **(spatial or {}), "outFields": name, "orderByFields": name,
                                        "returnDistinctValues": "true", "returnGeometry": "false",
                                        "resultRecordCount": cap, "f": "json"})
    features = data.get("features")
    if not isinstance(features, list):
        raise SourceChanged(f"{layer.title}: the reply has no list of values")
    values = [f["attributes"][name] for f in features]
    whole = not data.get("exceededTransferLimit") and len(values) < cap
    return [v for v in values if v is not None and str(v).strip()], whole


# --- reading a record -------------------------------------------------------------------------------------------------

def moment(ms: Any) -> datetime:
    if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms):
        raise ValueError(f"unreadable timestamp {ms!r}")
    if not -9e12 < ms < 7.3e12:
        raise ValueError(f"timestamp {ms!r} is out of range")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)).astimezone(NZ)


class Record:
    """One published record. An unreadable value becomes null with a line in `issues`, never a guess."""

    def __init__(self, feature: Any, info: Info, geojson: bool = False):
        self.info, self.issues = info, []
        values = feature.get("properties" if geojson else "attributes") if isinstance(feature, dict) else None
        self.values: dict[str, Any] = values if isinstance(values, dict) else {}
        oid = self.values.get(info.layer.oid)
        if oid is None and geojson and isinstance(feature, dict):
            oid = feature.get("id")
        self.oid = oid if type(oid) is int else None
        self.geometry = feature.get("geometry") if isinstance(feature, dict) else None

    def text(self, name: str) -> str | None:
        value = self.values.get(name)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            self.issues.append(f"{name} is unreadable")
            return None
        return " ".join(str(value).split()) or None

    def need(self, name: str) -> str:
        value = self.text(name)
        if value is None:
            raise ValueError(f"record has no {name}")
        return value

    def coded(self, name: str) -> str | None:
        """The published meaning of a coded value, or the code itself when the source gives none."""
        value = self.values.get(name)
        meaning = self.info.domains.get(name, {}).get(value)
        if meaning is not None:
            return meaning
        if value is not None and self.info.domains.get(name):
            self.issues.append(f"{name} {value!r} has no published meaning")
        return self.text(name)

    def number(self, name: str) -> float | int | None:
        value = self.values.get(name)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            self.issues.append(f"{name} {value!r} is not a number")
            return None
        return int(value) if float(value).is_integer() else round(value, 4)

    def when(self, name: str) -> datetime | None:
        value = self.values.get(name)
        if value is None:
            return None
        try:
            return moment(value)
        except ValueError as exc:
            self.issues.append(f"{name}: {exc}")
            return None

    def date(self, name: str) -> str | None:
        """A calendar date. Sources store midnight in UTC or in New Zealand; both read as the same New Zealand date."""
        when = self.when(name)
        return when.date().isoformat() if when else None

    def point(self) -> dict[str, float | None]:
        g = self.geometry if isinstance(self.geometry, dict) else {}
        x, y = g.get("x"), g.get("y")
        if "coordinates" in g and isinstance(g["coordinates"], list) and len(g["coordinates"]) >= 2:
            x, y = g["coordinates"][:2]
        if not is_position([x, y]):
            self.issues.append("no usable location")
            return {"latitude": None, "longitude": None}
        return {"latitude": round(y, 6), "longitude": round(x, 6)}

    def box(self) -> dict[str, float] | None:
        """The WGS84 box around the published line or area, to find it on a map."""
        g = self.geometry if isinstance(self.geometry, dict) else {}
        lines = g.get("paths", g.get("rings", g.get("coordinates")))
        if g.get("type") == "LineString":
            lines = [lines]
        try:
            spots = [p for line in lines for p in line]
        except TypeError:
            spots = []
        if not spots or not all(map(is_position, spots)):
            self.issues.append("no usable shape")
            return None
        lons, lats = [p[0] for p in spots], [p[1] for p in spots]
        return {"west": round(min(lons), 5), "south": round(min(lats), 5), "east": round(max(lons), 5), "north": round(max(lats), 5)}


def is_position(p: Any) -> bool:
    return (isinstance(p, (list, tuple)) and len(p) >= 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p[:2])
            and -180 <= p[0] <= 180 and -90 <= p[1] <= 90)


# --- matching names ---------------------------------------------------------------------------------------------------

SHORT = {"road": "rd", "street": "st", "saint": "st", "avenue": "ave", "av": "ave", "drive": "dr", "highway": "hwy",
         "crescent": "cres", "cr": "cres", "place": "pl", "terrace": "tce", "lane": "ln", "parade": "pde", "mount": "mt",
         "court": "ct", "close": "cl", "grove": "gr", "square": "sq", "north": "nth", "south": "sth"}


def plain(value: Any) -> str:
    """Text for comparing only: case, macrons, quotes, dashes, brackets and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(value or "")))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w/&]+", " ", text).casefold().split())


def road_words(value: Any) -> list[str]:
    return [SHORT.get(word, word) for word in re.split(r"[ /&]+", plain(value)) if word]


def has_words(value: Any, wanted: list[str]) -> bool:
    """The wanted words stand together, in order, as whole words."""
    words = road_words(value)
    return any(words[i:i + len(wanted)] == wanted for i in range(len(words) - len(wanted) + 1))


def show_box(box: dict[str, float] | None) -> str:
    return "map box {west},{south},{east},{north}".format(**box) if box else "no map position"


def quote(value: Any) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def one_of(name: str, given: str, published: list[str], keep: Callable[[str], str] = plain) -> str:
    """The published value the person means. Anything unknown is an error that lists the choices."""
    if not published:
        raise SourceChanged(f"the source lists no {name} values at all")
    for test in (lambda v: keep(v) == keep(given), lambda v: keep(given) and keep(v).startswith(keep(given)),
                 lambda v: keep(given) and keep(given) in keep(v)):
        hits = [v for v in published if test(v)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise InputError(f"{name} {given!r} could be any of: {', '.join(sorted(hits))}")
    raise InputError(f"unknown {name} {given!r}. The source lists: {', '.join(sorted(published))}")


def road_names(layer: Layer, name: str, term: str, where: str) -> list[str]:
    """The published spellings of a road, found whatever the case, macrons or Rd/Road form used."""
    wanted = road_words(term)
    if not wanted:
        raise InputError(f"{term!r} has no letters or digits to search for")
    kinds = set(SHORT.values())
    word = max((w for w in wanted if w not in kinds), key=len, default=max(wanted, key=len))
    if len(word) < 2 and len(wanted) == 1:
        raise InputError("give at least two letters of the road name")
    forms = [word, *(long for long, short in SHORT.items() if short == word)]
    # A vowel may carry a macron at the source; "_" stands for any one letter in the source's own search.
    tries = [[f"%{re.sub('[aeiou]', '_', form)}%" for form in forms]]
    if len(word) >= 5:  # then allow an apostrophe or dash inside the word
        tries.append(["%" + "%".join(word) + "%"])
    for number, patterns in enumerate(tries):
        like = " OR ".join(f"UPPER({name}) LIKE {quote(p.upper())}" for p in patterns)
        names, whole = distinct(layer, name, f"({where}) AND ({like})")
        hits = [n for n in names if has_words(n, wanted)]
        if not whole and not number:
            raise InputError(f"{term!r} is too general: over 2,000 road names could match. Add more of the name or a council.")
        if len(hits) > 60:
            raise InputError(f"{term!r} matches {len(hits)} different road names. Add more of the name or a council.")
        if hits:
            return hits
    return []


# --- the command line -------------------------------------------------------------------------------------------------

class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise InputError(message)


def latlon(value: str) -> tuple[float, float]:
    message = "must be LAT,LON in decimal degrees, for example -37.787,175.279"
    try:
        lat, lon = (float(part) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if -53 <= lon <= -28 and 160 <= lat <= 180:
        raise argparse.ArgumentTypeError(message + "; that looks like LON,LAT")
    if not (-53 <= lat <= -28 and (160 <= lon <= 180 or -180 <= lon <= -174)):
        raise argparse.ArgumentTypeError(message + "; that point is not in New Zealand")
    return lat, lon


def whole_number(low: int, high: int) -> Callable[[str], int]:
    def read(value: str) -> int:
        if not re.fullmatch(r"\d{1,7}", value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
        return int(value)
    return read


def add_output(parser: argparse.ArgumentParser, *, geojson: bool = True) -> None:
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    if geojson:
        parser.add_argument("--format", choices=("json", "geojson"), help="geojson prints a map-ready FeatureCollection")


def add_paging(parser: argparse.ArgumentParser, default: int = 50) -> None:
    parser.add_argument("--limit", type=whole_number(1, MAX_LIMIT), default=default, help=f"records to return, up to {MAX_LIMIT} (default {default})")
    parser.add_argument("--offset", type=whole_number(0, 9_999_999), default=0, help="skip this many matches, to read the next page")


def add_area(parser: argparse.ArgumentParser, radius: int = 1000, most: int = 20000) -> None:
    area = parser.add_mutually_exclusive_group()
    area.add_argument("--near", type=latlon, metavar="LAT,LON", help="records within --radius-m of this WGS84 point")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat", help="records that touch this WGS84 box")
    parser.add_argument("--radius-m", type=whole_number(1, most), help=f"metres around --near (default {radius}, up to {most})")
    parser.set_defaults(default_radius=radius)


def area_of(args: argparse.Namespace) -> dict[str, Any]:
    if args.radius_m is not None and args.near is None:
        raise InputError("--radius-m only works with --near")
    if args.near:
        return around(args.near, args.radius_m or args.default_radius)
    if args.bbox:
        return {"geometry": ",".join(map(str, args.bbox)), "geometryType": "esriGeometryEnvelope", "inSR": WGS84,
                "spatialRel": "esriSpatialRelIntersects"}
    return {}


def around(point: tuple[float, float], radius: int = 0) -> dict[str, Any]:
    spatial = {"geometry": f"{point[1]},{point[0]}", "geometryType": "esriGeometryPoint", "inSR": WGS84,
               "spatialRel": "esriSpatialRelIntersects"}
    if radius:
        spatial.update(distance=radius, units="esriSRUnit_Meter")
    return spatial


@dataclass
class Reply:
    """A finished answer: records, their geometry when a map was asked for, and where they came from."""
    rows: list[dict[str, Any]]
    meta: dict[str, Any]
    geometries: list[Any] = field(default_factory=list)


def source_note(found: Found) -> dict[str, Any]:
    layer = found.info.layer
    out: dict[str, Any] = {"source": layer.key, "title": layer.title, "publisher": layer.publisher, "licence": layer.licence,
                           "source_url": layer.url, "query_url": found.query_url,
                           "latest_data": found.info.edited.isoformat(timespec="seconds") if found.info.edited else None,
                           "latest_data_meaning": layer.edit_note if found.info.edited else "the source does not say when the layer was last edited",
                           "total_matches": found.total, "returned": len(found.rows), "offset": found.offset,
                           "next_offset": found.next_offset, "partial": found.partial}
    if found.skipped or found.missing:
        out.update(skipped_count=len(found.skipped) + found.missing, skipped=found.skipped[:20])
    return out


def shortfall(found: Found, paged: bool = True) -> list[str]:
    notes = []
    if found.skipped:
        ids = ", ".join(str(s["source_id"]) for s in found.skipped[:10])
        notes.append(f"Partial: {len(found.skipped)} record(s) could not be read and are left out (source ids {ids}).")
    if found.missing:
        notes.append(f"Partial: the source counted {found.missing} more record(s) than it sent.")
    if found.next_offset is not None:
        more = f"Continue with --offset {found.next_offset}, or narrow the search." if paged else "Raise --limit or narrow the search to see the rest."
        notes.append(f"Partial: this is {len(found.rows)} of {found.total} matches. {more}")
    return notes


def answer(found: Found, notes: list[str] | None = None, **extra: Any) -> Reply:
    """One layer's records with its provenance."""
    info = source_note(found)
    layer = found.info.layer
    meta: dict[str, Any] = dict(provenance(layer.url, layer.publisher, licence=layer.licence, latest_data=info["latest_data"]))
    for key in ("latest_data_meaning", "query_url", "total_matches", "returned", "offset", "next_offset", "partial"):
        meta[key] = info[key]
    meta["skipped_count"] = info.get("skipped_count", 0)
    if info.get("skipped"):
        meta["skipped"] = info["skipped"]
    meta["time_zone"] = "Pacific/Auckland"
    meta.update(extra)
    meta["notes"] = [*shortfall(found, paged=False), *found.notes, *(notes or [])]
    return Reply(found.rows, meta, found.geometries)


def gather(asks: list[tuple[Layer, Callable[[], Found]]], source_url: str, publisher: str, licence: str,
           notes: list[str] | None = None, **extra: Any) -> Reply:
    """Several sources in one answer. One that fails is named and makes the answer partial; if all fail, so does the answer."""
    rows, geometries, sources, failures, said = [], [], [], [], []
    for layer, ask in asks:
        try:
            found = ask()
        except InputError:
            raise
        except (nzfetch.FetchError, *BAD_REPLY) as exc:
            failures.append((layer.title, Failed(exc)))
            sources.append({"source": layer.key, "title": layer.title, "publisher": layer.publisher, "licence": layer.licence,
                            "source_url": layer.url, "failed": True, **source_failures.describe(failures[-1][1])})
            said.append(f"Partial: {layer.title} could not be read, so nothing from it is shown ({exc}).")
            continue
        rows += [{"source": layer.key, **row} for row in found.rows]
        geometries += found.geometries
        sources.append({k: v for k, v in source_note(found).items() if k not in ("offset", "next_offset")})
        said += [f"{layer.title}: {note}" for note in [*shortfall(found, paged=False), *found.notes]]
    if len(failures) == len(asks):
        code, message, wait = source_failures.combine(failures)
        raise Failed(message, code, wait)
    good = [s for s in sources if not s.get("failed")]
    dates = [s["latest_data"] for s in good if s["latest_data"] and (s["returned"] or not rows)]
    meta: dict[str, Any] = dict(provenance(source_url, publisher, licence=licence, latest_data=max(dates) if dates else None))
    by_key = {s["source"]: s for s in good}
    for row in rows:
        source = by_key[row["source"]]
        row.update(provenance(source["source_url"], source["publisher"], licence=source["licence"],
                              latest_data=source["latest_data"], retrieved_at=meta["retrieved_at"]))
    meta.update(total_matches=sum(s["total_matches"] for s in good), returned=len(rows),
                partial=bool(failures) or any(s["partial"] for s in good),
                skipped_count=sum(s.get("skipped_count", 0) for s in good), time_zone="Pacific/Auckland", **extra, sources=sources,
                notes=[*said, *(notes or [])])
    return Reply(rows, meta, geometries)


def code_of(exc: Exception) -> int:
    if isinstance(exc, InputError):
        return 2
    if isinstance(exc, nzfetch.Blocked):
        return 4
    if isinstance(exc, nzfetch.UnexpectedReply):
        return 6
    if isinstance(exc, nzfetch.FetchError):
        return 6 if exc.status in (400, 404, 410) else 5
    return 6


class Failed(Exception):
    """A failure with its exit code, so that several sources can be reported together."""

    def __init__(self, exc: Exception | str, code: int | None = None, retry_after: str | None = None):
        super().__init__(str(exc))
        self.code = code if code is not None else code_of(exc)
        self.retry_after = retry_after or getattr(exc, "retry_after", None)


def join_arguments(argv: list[str]) -> list[str]:
    """Let `--near -37.8,175.3` work: argparse would read the minus sign as another option."""
    out: list[str] = []
    for word in argv:
        if out and out[-1] in ("--near", "--at", "--bbox") and re.match(r"-\d", word):
            out[-1] += "=" + word
        else:
            out.append(word)
    return out


def run(parser: argparse.ArgumentParser, handle: Callable[[argparse.Namespace], Reply], show: Callable[[dict[str, Any]], str],
        source_url: str, publisher: str, argv: list[str] | None = None, *, licence: str | None = None) -> int:
    argv = join_arguments(sys.argv[1:] if argv is None else argv)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        args = cli_args.parse(parser, argv)
        reply = handle(args)
    except (Failed, nzfetch.FetchError, *BAD_REPLY) as exc:
        code = exc.code if isinstance(exc, Failed) else code_of(exc)
        message = str(exc) if isinstance(exc, (InputError, SourceChanged, Failed)) else (
            f"network error: {exc}" if isinstance(exc, nzfetch.FetchError) else f"the source's reply could not be read: {exc!r}")
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(source_url, publisher, licence=licence),
                                            retry_after=getattr(exc, "retry_after", None)), ensure_ascii=False, indent=2))
        else:
            print(f"error: {message} ({source_url})", file=sys.stderr)
        return code
    if getattr(args, "format", None) == "geojson":
        features = [{"type": "Feature", "geometry": g if isinstance(g, dict) and "coordinates" in g else None, "properties": row}
                    for row, g in zip(reply.rows, reply.geometries)]
        print(json.dumps(geojson_envelope(features, reply.meta), ensure_ascii=False))
    elif machine:
        print(json.dumps(result_envelope(reply.rows, reply.meta), ensure_ascii=False, indent=2))
    else:
        total = reply.meta.get("total_matches")
        print(f"{len(reply.rows)} of {total} records" if total is not None else f"{len(reply.rows)} records")
        for row in reply.rows:
            line = show(row)
            print("- " + line + (f" [{'; '.join(row['issues'])}]" if row.get("issues") else ""))
        for note in reply.meta["notes"]:
            print("Note: " + note)
        for source in reply.meta.get("sources") or [reply.meta]:
            edited = f", last edited {source['latest_data']}" if source.get("latest_data") else ""
            trouble = " (could not be read)" if source.get("failed") else ""
            print(f"Source{trouble}: {source['publisher']}, {source['source_url']}{edited}. {source['licence']}")
        print(f"Retrieved {reply.meta['retrieved_at']}")
    return 0
