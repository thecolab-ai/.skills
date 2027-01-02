#!/usr/bin/env python3
"""Read public ArcGIS layers and print answers with their provenance (stdlib only)."""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode, urlsplit

from provenance import error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
PAGE = 1000
MAX_PAGES = 20


class SkillError(Exception):
    """A failure with its exit code: 2 input, 4 blocked, 5 unavailable, 6 changed source."""

    def __init__(self, code, message, retry_after=None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class BadRecord(ValueError):
    """One source record that cannot be used. The others still can."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise SkillError(2, message)


# ---- requests ----

def get_json(url, timeout=20, *, paged=False, **params):
    """One request. Every failure becomes a SkillError, never an empty answer."""
    params.setdefault("f", "json")
    address = url + "?" + urlencode(params)
    try:
        reply = nzfetch.fetch_json(address, timeout=timeout, allowed_hosts=(urlsplit(url).hostname,), same_page=True)
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: blocked: {exc}", exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SkillError(6, f"the map service rejected the request or changed: {exc}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc}", exc.retry_after) from exc
    except ValueError as exc:
        raise SkillError(6, f"the map service sent something unexpected: {exc}") from exc
    if not isinstance(reply, dict):
        raise SkillError(6, "the map service sent something other than an object")
    if "error" in reply:
        detail = reply["error"] if isinstance(reply["error"], dict) else {}
        code, text = detail.get("code"), detail.get("message") or "no detail"
        if code in (401, 403, 429, 498, 499):
            raise SkillError(4, f"network error: blocked: the map service refused access ({code}: {text})")
        if isinstance(code, int) and code >= 500:
            raise SkillError(5, f"network error: the map service failed ({code}: {text})")
        raise SkillError(6, f"the map service rejected the query, so its fields may have changed ({code}: {text})")
    try:
        return empty_page.no_error(reply, ignore=("exceededTransferLimit",) if paged else ())
    except ValueError as exc:
        raise SkillError(6, str(exc)) from exc


def describe(layer, fields):
    """Layer metadata, after checking that every field this skill reads still exists."""
    info = get_json(layer)
    present = {f.get("name") for f in info.get("fields") or [] if isinstance(f, dict)}
    missing = sorted(set(fields) - present)
    if missing:
        raise SkillError(6, f"source schema changed: {info.get('name') or layer} no longer has {', '.join(missing)}")
    return info


def count(layer, where="1=1", spatial=None):
    total = get_json(layer + "/query", where=where, returnCountOnly="true", **(spatial or {})).get("count")
    if type(total) is not int or total < 0:
        raise SkillError(6, "the map service did not return a record count")
    return total


def page(layer, fields, oid, where="1=1", *, order=None, offset=0, size=PAGE, geometry=False, spatial=None):
    """One page of features, and whether the service says more follow."""
    reply = get_json(layer + "/query", paged=True, where=where, outFields=",".join(fields), orderByFields=order or oid,
                     resultOffset=offset, resultRecordCount=size, returnGeometry=str(bool(geometry)).lower(),
                     outSR=4326, **(spatial or {}))
    rows = reply.get("features")
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("attributes"), dict) for r in rows):
        raise SkillError(6, "source schema changed: the map service returned no feature list")
    return rows, bool(reply.get("exceededTransferLimit"))


def read_all(layer, fields, oid, where="1=1", *, geometry=False, spatial=None):
    """Every matching feature, once each, and a note when the service returned fewer than it counted."""
    expected = count(layer, where, spatial)
    rows = {}
    offset = 0
    for _ in range(MAX_PAGES):
        if not expected:
            break
        found, more = page(layer, fields, oid, where, offset=offset, geometry=geometry, spatial=spatial)
        for row in found:
            rows[row["attributes"].get(oid)] = row
        offset += len(found)
        if not more or not found:
            break
    short = expected - len(rows)
    note = f"The service counted {expected} records but returned {len(rows)}, so {short} are missing here." if short > 0 else None
    if expected and not rows:
        raise SkillError(6, f"the map service counted {expected} records but returned none")
    return list(rows.values()), note


def shapes(layer, ids, oid):
    """The published shapes of some features as WGS84 GeoJSON, keyed by object ID."""
    found = {}
    for start in range(0, len(ids), 50):
        batch = ids[start:start + 50]
        reply = get_json(layer + "/query", objectIds=",".join(map(str, batch)), outFields=oid,
                         returnGeometry="true", outSR=4326, f="geojson")
        if reply.get("type") != "FeatureCollection" or not isinstance(reply.get("features"), list):
            raise SkillError(6, "source schema changed: no GeoJSON shapes")
        for feature in reply["features"]:
            key = (feature.get("properties") or {}).get(oid, feature.get("id"))
            found[key] = feature.get("geometry")
    return found


# ---- values ----

def text(value):
    """Trimmed text, or None for blank and missing."""
    if value is None:
        return None
    return re.sub(r"\s+", " ", str(value)).strip() or None


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def fold(value):
    """Lower-case words without macrons or punctuation, for matching."""
    plain = unicodedata.normalize("NFD", (value or "").casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).replace("'", "").replace("\u2019", "")
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def has_words(wanted, *values):
    """Every wanted word starts a word in the values."""
    words = fold(wanted).split()
    stock = [w for v in values if v for w in fold(v).split()]
    return bool(words) and all(any(s.startswith(w) for s in stock) for w in words)


def search_words(value, option):
    if not fold(value):
        raise SkillError(2, f"{option} needs at least one letter or number")
    return value


def choose(value, published, option):
    """The published spellings a filter value stands for. An unknown value is an error."""
    known = sorted({p for p in published if p}, key=fold)
    wanted = [p for p in known if fold(p) == fold(value)] or [p for p in known if fold(value) and fold(value) in fold(p)]
    if not wanted:
        spellings = {fold(k): k for k in reversed(known)}
        raise SkillError(2, f"unknown {option} {value!r}. The source uses: {', '.join(sorted(spellings.values(), key=fold))}")
    return set(wanted)


def quote(value):
    """Text for an ArcGIS LIKE pattern: quotes doubled, wildcards taken out."""
    return re.sub(r"[%_\\\x00-\x1f]", " ", value).replace("'", "''").strip()


def coded(info):
    """Field name to {code: label} from the layer's own value lists."""
    lists = {}
    for field in info.get("fields") or []:
        values = (field.get("domain") or {}).get("codedValues")
        if isinstance(values, list):
            lists[field["name"]] = {v.get("code"): v.get("name") for v in values}
    return lists


def moment(ms):
    if type(ms) not in (int, float) or not math.isfinite(ms):
        raise BadRecord("missing or invalid date")
    try:
        return EPOCH + timedelta(milliseconds=ms)
    except OverflowError as exc:
        raise BadRecord("date out of range") from exc


def utc(ms):
    return None if ms is None else moment(ms).isoformat(timespec="seconds").replace("+00:00", "Z")


def nz(ms):
    """A true UTC timestamp as New Zealand time, with the offset in force on that day."""
    return None if ms is None else moment(ms).astimezone(NZ).isoformat(timespec="minutes")


def ahead(ms):
    """True for a date more than a day in the future, which a record of something done cannot have."""
    return moment(ms) > datetime.now(timezone.utc) + timedelta(days=1)


def written(ms, times=False):
    """A date the source stores as local clock time without a zone: read as written, never shifted."""
    if ms is None:
        return None
    return moment(ms).strftime("%Y-%m-%d %H:%M" if times else "%Y-%m-%d")


def around(centre, radius_km):
    """Query arguments for features within a distance of a (lon, lat) point, measured by the service."""
    return {"geometry": f"{centre[0]},{centre[1]}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "distance": radius_km * 1000, "units": "esriSRUnit_Meter"}


def at(centre):
    """Query arguments for features whose shape covers a (lon, lat) point."""
    return {"geometry": f"{centre[0]},{centre[1]}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects"}


def inside(box):
    """Query arguments for features that touch a west,south,east,north box."""
    return {"geometry": ",".join(map(str, box)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects"}


def place(args, default_km):
    """Query arguments from --lat/--lon or --bbox, or None."""
    centre, radius = spot(args, default_km)
    if centre and args.bbox:
        raise SkillError(2, "use --lat and --lon or --bbox, not both")
    return around(centre, radius) if centre else inside(args.bbox) if args.bbox else None


def point(row):
    shape = row.get("geometry") or {}
    lon, lat = number(shape.get("x")), number(shape.get("y"))
    if lon is None or lat is None or not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    return lon, lat


def km(a, b):
    """Straight-line distance between two (lon, lat) points."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


def parse_rows(rows, parse, name, *, allow_all_bad=False):
    """Parse each record on its own. Unusable ones are named, not hidden, and do not stop the rest."""
    good, skipped = [], []
    for row in rows:
        try:
            good.append(parse(row))
        except (BadRecord, KeyError, TypeError, ValueError) as exc:
            skipped.append({"record": name(row), "reason": str(exc) or type(exc).__name__})
    if rows and not good and not allow_all_bad:
        raise SkillError(6, f"source schema changed: none of {len(rows)} records could be read ({skipped[0]['reason']})")
    return good, skipped


# ---- arguments and output ----

def spot_arguments(parser, default_km):
    parser.add_argument("--lat", type=float, help="WGS84 latitude, negative in New Zealand")
    parser.add_argument("--lon", type=float, help="WGS84 longitude")
    parser.add_argument("--radius-km", type=float, help=f"with --lat and --lon, how far to look (default {default_km} km)")


def spot(args, default_km):
    """((lon, lat), radius) from --lat, --lon and --radius-km, or (None, None)."""
    if args.lat is None and args.lon is None:
        if args.radius_km is not None:
            raise SkillError(2, "--radius-km needs --lat and --lon")
        return None, None
    if args.lat is None or args.lon is None:
        raise SkillError(2, "give both --lat and --lon")
    if not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        raise SkillError(2, "--lat must be within -90 to 90 and --lon within -180 to 180")
    radius = default_km if args.radius_km is None else args.radius_km
    if not (math.isfinite(radius) and 0 < radius <= 500):
        raise SkillError(2, "--radius-km must be more than 0 and at most 500")
    return (args.lon, args.lat), radius


def limit_argument(parser, default):
    parser.add_argument("--limit", type=int, default=default, help=f"most records to print (default {default})")
    parser.add_argument("--offset", type=int, default=0, help="records to pass over, to read the next part")


def check_limit(args):
    if not 1 <= args.limit <= 2000 or args.offset < 0:
        raise SkillError(2, "--limit must be 1 to 2000 and --offset 0 or more")


def cut(records, args):
    """The part asked for, and a note when it is not everything that matched."""
    if args.offset and args.offset >= len(records):
        raise SkillError(2, f"--offset {args.offset} is past the end: {len(records)} records match")
    shown = records[args.offset:args.offset + args.limit]
    return shown, cut_note(len(shown), len(records), args)


def cut_note(shown, total, args):
    if shown == total:
        return None
    following = args.offset + shown
    more = f" Use --offset {following} for more." if following < total else ""
    return f"Showing records {args.offset + 1} to {following} of {total} that match.{more}"


def answer(records, *, source, publisher, licence, latest=None, matched=None, skipped=(), notes=(), short=None, **extra):
    """A success envelope. `short` says the records are not all of the answer because the source fell short."""
    meta = provenance(source, publisher, licence=licence, latest_data=latest)
    meta.update(returned=len(records), matched=len(records) if matched is None else matched,
                partial=bool(skipped or short), skipped_count=len(skipped), skipped=list(skipped)[:20], **extra)
    warnings = [n for n in (short, *notes) if n]
    if skipped:
        warnings.insert(0, f"{len(skipped)} source records could not be read and are left out. See skipped.")
    meta["notes"] = warnings
    return result_envelope(records, meta)


def as_geojson(payload, geometries):
    """Turn an answer into GeoJSON. `geometries` lines up with its results."""
    features = [{"type": "Feature", "properties": r, "geometry": g} for r, g in zip(payload["results"], geometries)]
    missing = sum(g is None for g in geometries)
    if missing:
        payload["meta"]["notes"].append(f"{missing} records have no mapped shape.")
    return geojson_envelope(features, payload["meta"])


def run(parser, argv, *, source, publisher, line):
    """Parse, ask, print, and return the exit code."""
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or "geojson" in argv or "--format=geojson" in argv
    try:
        args = cli_args.parse(parser, argv)
        try:
            payload = args.ask(args)
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise SkillError(6, f"source schema changed: {type(exc).__name__}: {exc}") from exc
    except SkillError as exc:
        if machine:
            meta = provenance(source, publisher)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), ensure_ascii=False, indent=2))
        else:
            wait = f" (retry after: {exc.retry_after})" if exc.retry_after else ""
            print(f"error: {exc}{wait}", file=sys.stderr)
        return exc.code
    if machine:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    meta = payload["meta"]
    if not payload["results"]:
        print("No matching records.")
    for record in payload["results"]:
        print(line(record))
    print()
    for note in meta["notes"]:
        print(f"Note: {note}")
    if meta.get("latest_data"):
        print(f"Data date: {meta['latest_data']} ({meta.get('latest_data_means', 'as stated by the source')})")
    print(f"Source: {meta['publisher']}, {meta['source_url']}")
    if meta.get("licence"):
        print(f"Terms: {meta['licence']}")
    print(f"Retrieved: {meta['retrieved_at']}")
    return 0
