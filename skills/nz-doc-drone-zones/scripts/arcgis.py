#!/usr/bin/env python3
"""Read-only ArcGIS feature-layer access and command-line plumbing for this skill."""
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
from itertools import combinations, product
from pathlib import Path
from urllib.parse import quote, urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "services1.arcgis.com"
TIMEOUT = 20
PAGE = 1000
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
# Letters a published name may hold where a search has the plain vowel.
MARKED = {"a": "Ā", "e": "ĒÉ", "i": "Ī", "o": "Ō", "u": "Ū"}
LONGEST = 1400  # characters of an encoded where clause. The server answers HTTP 404 to about 2,000 in all
# What a parser may raise on one odd record. The record is then named and skipped.
ODD_RECORD = (KeyError, TypeError, ValueError, OverflowError, AttributeError)


class InputError(ValueError):
    """The request cannot be answered as asked: exit 2."""


class SourceError(ValueError):
    """The source answered with something this skill does not recognise: exit 6."""


class ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise InputError(message)


# Values

def text(value) -> str | None:
    """The published text, or None when blank."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"expected text, got {type(value).__name__}")
    return value.strip() or None


def required(value) -> str:
    found = text(value)
    if found is None:
        raise ValueError("required text is blank")
    return found


def number(value):
    """The published number, or None when absent."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("expected a number")
    return int(value) if isinstance(value, float) and value.is_integer() else value


def moment(ms) -> datetime | None:
    """ArcGIS epoch milliseconds (UTC, negative before 1970) as New Zealand time."""
    if ms is None:
        return None
    if isinstance(ms, bool) or not isinstance(ms, (int, float)):
        raise ValueError("expected a date in milliseconds")
    return (EPOCH + timedelta(milliseconds=ms)).astimezone(NZ)


def nz_time(ms) -> str | None:
    when = moment(ms)
    return when.isoformat(timespec="seconds") if when else None


def nz_date(ms) -> str | None:
    when = moment(ms)
    return when.date().isoformat() if when else None


def now() -> datetime:
    return datetime.now(timezone.utc).astimezone(NZ)


def fold(value: str | None) -> str:
    """Lower case without macrons or punctuation, for matching only."""
    plain = unicodedata.normalize("NFD", (value or "").casefold())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(re.findall("[a-z0-9]+", re.sub("['\u2018\u2019\u02bc`]", "", plain)))


def words(value: str | None, what: str) -> list[str]:
    """Search words from a command-line value, or an error when there is nothing to search for."""
    if value is None:
        return []
    found = fold(value).split()
    if not found:
        raise InputError(f"{what} needs at least one letter or digit")
    return found


def has_words(wanted: list[str], *values) -> bool:
    """Every wanted word starts a word of the published text."""
    have = fold(" ".join(value for value in values if value)).split()
    return all(any(word.startswith(want) for word in have) for want in wanted)


def quoted(value: str) -> str:
    """A string literal for a where clause."""
    return "'" + value.replace("'", "''") + "'"


def like(column: str, wanted: list[str]) -> str:
    """A where clause that finds at least every name ``has_words`` would accept.

    The service compares letters exactly, so a vowel may be published with a macron, a final s may
    follow an apostrophe, and an apostrophe may follow the first letter (D'Urville, O'Connor).
    Check the answer with ``has_words``.
    """
    def clause(word, spelled):
        """The word with any character for each vowel, or with each likely spelling of its vowels."""
        vowels = [spot for spot, char in enumerate(word) if char in "aeiou"]
        found = ["".join("_" if char in "aeiou" else char.upper() for char in word)]
        if spelled:
            most = 3 if len(vowels) < 4 else 2  # macrons in one word
            found = []
            for marked in (spots for many in range(most + 1) for spots in combinations(vowels, many)):
                for marks in product(*(MARKED[word[spot]] for spot in marked)):
                    letters = list(word.upper())
                    for spot, letter in zip(marked, marks):
                        letters[spot] = letter
                    found.append("".join(letters))
        if len(word) > 3 and (word[0] in "oa" or word[0] in "dlm" and word[1] in "aeiou"):
            found.append(found[0][0] + "_" + found[0][1:])
        if len(word) > 2 and word.endswith("s"):
            found += [f"{form[:-1]}_S" for form in found]
        return "(" + " OR ".join(f"UPPER({column}) LIKE '%{form}%'" for form in found) + ")"

    # Any character for each vowel fits half the names when a word has few consonants, so those words
    # are spelled out first, while the address stays shorter than the server accepts.
    chosen = list(dict.fromkeys(word for word in wanted if len(word) > 2)) or wanted
    clauses = {word: clause(word, False) for word in chosen}
    for word in sorted(chosen, key=lambda word: sum(char not in "aeiou" for char in word)):
        if sum(char in "aeiou" for char in word) > 3 and sum(char not in "aeiou" for char in word) > 3:
            continue  # a stand-in for each vowel is narrow enough, and allows any number of macrons
        spelled = {**clauses, word: clause(word, True)}
        if len(quote(" AND ".join(spelled.values()))) <= LONGEST:
            clauses = spelled
    return " AND ".join(clauses.values())


def pick(value: str | None, allowed, what: str) -> str | None:
    """The published spelling of a filter value, or an error that lists the real ones."""
    if value is None:
        return None
    for option in allowed:
        if fold(option) == fold(value):
            return option
    raise InputError(f"unknown {what} {value!r}. Published values: {', '.join(sorted(allowed))}")


# Requests

def call(url: str, **params) -> dict:
    params.setdefault("f", "json")
    reply = nzfetch.fetch_json(
        url + "?" + urlencode(params), timeout=TIMEOUT, allowed_hosts=(HOST,)
    )
    if not isinstance(reply, dict):
        raise SourceError("the map service did not send an object")
    if "error" in reply:  # sent with HTTP 200
        problem = reply["error"] if isinstance(reply["error"], dict) else {}
        code = problem.get("code")
        said = f"the map service answered with error {code}: {problem.get('message') or 'no message'}"
        if code == 429:
            raise nzfetch.RateLimited(said, retry_after=nzfetch.earlier_wait())
        if code in (401, 403, 498, 499):
            raise nzfetch.Blocked(said)
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError(said)
        raise SourceError(said)
    return reply


@dataclass
class Layer:
    url: str
    name: str
    edited: datetime
    domains: dict


def open_layer(url: str, item: str, fields: dict[str, str]) -> Layer:
    """Read the layer description and refuse a layer whose identity or used fields have changed.

    ``fields`` maps each field this skill reads to its ArcGIS type without ``esriFieldType``.
    """
    info = call(url)
    if info.get("serviceItemId") != item:
        raise SourceError("the layer now belongs to a different published item")
    listed = info.get("fields")
    if not isinstance(listed, list):
        raise SourceError("the layer lists no fields")
    kinds, domains = {}, {}
    for entry in listed:
        kinds[entry.get("name")] = str(entry.get("type", "")).removeprefix("esriFieldType")
        coded = (entry.get("domain") or {}).get("codedValues") or []
        domains[entry.get("name")] = {pair["code"]: pair["name"] for pair in coded}
    changed = sorted(name for name, kind in fields.items() if kinds.get(name) != kind)
    if changed:
        raise SourceError(f"layer fields are missing or changed type: {', '.join(changed)}")
    editing = info.get("editingInfo") or {}
    edited = moment(editing.get("dataLastEditDate") or editing.get("lastEditDate"))
    if edited is None or edited > now() + timedelta(days=1):
        raise SourceError("the layer states no usable edit time")
    return Layer(url, str(info.get("name")), edited, domains)


def count(url: str, where: str = "1=1", **extra) -> int:
    total = call(url + "/query", where=where, returnCountOnly="true", **extra).get("count")
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        raise SourceError("the map service sent no record count")
    return total


@dataclass
class Rows:
    features: list
    matched: int
    warnings: list = field(default_factory=list)
    partial: bool = False


def read(url: str, fields, *, where="1=1", order="OBJECTID", offset=0, limit=None,
         positions=False, oid="OBJECTID", **extra) -> Rows:
    """Read matching features, page by page, and prove how many there are.

    ``limit=None`` reads them all. The total comes from the service's own count, so a page that
    is cut short shows up as partial instead of looking complete. ``extra`` goes to the service
    as sent, including the ``geometry`` of ``near`` and ``inside``. ``positions`` asks for shapes.
    """
    if ("geometryType" in extra) != ("geometry" in extra):
        raise RuntimeError("a location filter must name both its geometry and its type")
    names = [oid, *(name for name in fields if name != oid)]
    query = {"where": where, "outFields": ",".join(names), **extra}
    if positions:
        query["outSR"] = 4326
    query["returnGeometry"] = "true" if positions else "false"
    found: dict = {}
    more = True
    repeated = 0
    while more and (limit is None or len(found) < limit):
        size = PAGE if limit is None else min(PAGE, limit - len(found))
        page = call(url + "/query", orderByFields=order, resultRecordCount=size,
                    resultOffset=offset + len(found) + repeated, **query)
        features = page.get("features")
        if not isinstance(features, list):
            raise SourceError("the map service sent no feature list")
        before = len(found)
        for feature in features:
            attributes = feature.get("attributes") if isinstance(feature, dict) else None
            if not isinstance(attributes, dict) or set(names) - set(attributes):
                raise SourceError("records no longer hold the fields this skill reads")
            if attributes[oid] in found:
                repeated += 1
            else:
                found[attributes[oid]] = feature
        more = bool(page.get("exceededTransferLimit"))
        if len(found) == before:
            break
    result = Rows(list(found.values()), len(found))
    if more or offset or repeated:
        result.matched = count(url, **{k: v for k, v in query.items()
                                       if k not in ("outFields", "returnGeometry", "outSR")})
    if limit is None and len(found) < result.matched - offset:
        result.partial = True
        result.warnings.append(f"Only {len(found)} of {result.matched} matching records arrived.")
    return result


def near(lat: float, lon: float, metres: int | None = None) -> dict:
    """Query arguments for features at a WGS84 point, or within a distance of it."""
    query = {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
             "spatialRel": "esriSpatialRelIntersects"}
    if metres:
        query.update(distance=metres, units="esriSRUnit_Meter")
    return query


def inside(box) -> dict:
    """Query arguments for features that touch a WGS84 west, south, east, north box."""
    return {"geometry": ",".join(map(str, box)), "geometryType": "esriGeometryEnvelope",
            "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}


def lon_lat(feature) -> tuple[float, float] | None:
    """A point feature's WGS84 position, or None when it has none."""
    shape = feature.get("geometry")
    if not shape:
        return None
    x, y = number(shape.get("x")), number(shape.get("y"))
    if x is None or y is None:
        return None
    if not (165 <= x <= 180 and -48 <= y <= -33):
        raise ValueError("position is outside New Zealand")
    return round(x, 6), round(y, 6)


def distance_m(lat1, lon1, lat2, lon2) -> int:
    """Straight-line metres between two points."""
    a, b = math.radians(lat1), math.radians(lat2)
    h = (math.sin((b - a) / 2) ** 2
         + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return round(2 * 6371008.8 * math.asin(math.sqrt(h)))


def cut(results: list, args) -> dict:
    """The page of an already complete list that ``--limit`` and ``--offset`` ask for."""
    return {"results": results[args.offset:args.offset + args.limit],
            "matched": len(results), "offset": args.offset}


# Command line

def add_output(parser) -> None:
    parser.add_argument("--json", action="store_true", help="print one JSON object")


def add_paging(parser, default: int, top: int) -> None:
    parser.add_argument("--limit", type=whole(1, top), default=default, metavar="N",
                        help=f"most records to return, 1 to {top} (default {default})")
    parser.add_argument("--offset", type=whole(0, 1_000_000), default=0, metavar="N",
                        help="skip this many matches, to read the next page")


def add_point(parser, needed=True) -> None:
    parser.add_argument("--lat", type=latitude, required=needed, metavar="LAT",
                        help="WGS84 latitude in decimal degrees, for example -36.85")
    parser.add_argument("--lon", type=longitude, required=needed, metavar="LON",
                        help="WGS84 longitude in decimal degrees, for example 174.76")


def add_bbox(parser) -> None:
    parser.add_argument("--bbox", type=parse_bbox, metavar="W,S,E,N",
                        help="WGS84 box: west,south,east,north")


def whole(low: int, high: int):
    def convert(value: str) -> int:
        try:
            found = int(value)
        except ValueError:
            found = low - 1
        if not low <= found <= high:
            raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
        return found
    return convert


def _degrees(value: str, ranges, message: str) -> float:
    try:
        found = float(value)
    except ValueError:
        found = math.nan
    if not any(low <= found <= high for low, high in ranges):
        raise argparse.ArgumentTypeError(f"{message}. Check the order")
    return found


def latitude(value: str) -> float:
    return _degrees(value, [(-53, -29)], "New Zealand latitude, with its outlying islands, runs from -53 to -29")


def longitude(value: str) -> float:
    return _degrees(value, [(165, 180), (-180, -175)],
                    "New Zealand longitude runs from 165 to 180, or -180 to -175 at the Chatham and Kermadec Islands")


@dataclass
class Answer:
    """What a command found, ready to print."""
    source_url: str
    publisher: str
    licence: str
    results: list
    edited: datetime
    edited_means: str
    matched: int | None = None
    offset: int = 0
    warnings: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    partial: bool = False
    # True when ``offset`` counts the service's own records, so unreadable ones take up places too.
    service_paged: bool = False
    extra: dict = field(default_factory=dict)
    features: list | None = None

    def meta(self) -> dict:
        meta = provenance(self.source_url, self.publisher, licence=self.licence,
                          latest_data=self.edited.isoformat(timespec="seconds"))
        matched = len(self.results) if self.matched is None else self.matched
        shown = self.offset + len(self.results) + (len(self.skipped) if self.service_paged else 0)
        meta.update(latest_data_meaning=self.edited_means, time_zone="Pacific/Auckland",
                    matched=matched, returned=len(self.results), offset=self.offset,
                    more_available=shown < matched, partial=self.partial or bool(self.skipped),
                    skipped=len(self.skipped), warnings=list(self.warnings), **self.extra)
        if self.skipped:
            meta["skipped_records"] = self.skipped[:20]
            meta["warnings"].insert(0, f"{len(self.skipped)} unreadable source records were left out.")
        if meta["more_available"] and not self.partial:
            meta["next_offset"] = shown
        return meta


def parse_each(features: list, parse, oid="OBJECTID", names=()) -> tuple[list, list]:
    """Parse every feature. Odd records are named and skipped, but all of them odd is a change.

    ``names`` lists the attributes that say which record it was, for the skipped list.
    """
    good, skipped = [], []
    for feature in features:
        try:
            good.append(parse(feature))
        except ODD_RECORD as exc:
            row = feature["attributes"]
            called = " / ".join(str(row[name])[:80] for name in names if row.get(name))
            skipped.append({"record": row.get(oid), "name": called or None,
                            "reason": f"{type(exc).__name__}: {exc}"[:160]})
    if skipped and not good:
        raise SourceError(f"none of {len(skipped)} records could be read ({skipped[0]['reason']})")
    return good, skipped


def run(argv, build, fallback: tuple[str, str, str], line) -> int:
    try:
        code = _run(argv, build, fallback, line)
        sys.stdout.flush()
        return code
    except BrokenPipeError:  # the reader, such as head, had enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


def _run(argv, build, fallback, line) -> int:
    """Parse arguments, run the chosen command and print its answer or its error.

    ``build`` returns the parser, whose commands set ``run``. ``fallback`` is the source URL,
    publisher and licence to report with an error. ``line`` turns one result into text.
    """
    argv = sys.argv[1:] if argv is None else argv
    machine = any(arg == "--json" or arg == "--format" or arg.startswith("--format=") for arg in argv)
    retry = None
    try:
        args = build().parse_args(argv)
        answer = args.run(args)
        meta = answer.meta()
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", nzfetch.wait_with(4, exc.retry_after)
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, f"the source has changed: {exc}"
    except nzfetch.FetchError as exc:
        code, message, retry = 5, f"network error: {exc}", nzfetch.wait_with(5, exc.retry_after)
    except (json.JSONDecodeError, *ODD_RECORD) as exc:
        code, message = 6, f"the source has changed: {exc}"
    else:
        if getattr(args, "format", "json") == "geojson":
            print(json.dumps(geojson_envelope(answer.features or [], meta), ensure_ascii=False))
        elif machine:
            print(json.dumps(result_envelope(answer.results, meta), indent=2, ensure_ascii=False))
        else:
            print_text(answer.results, meta, line)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(*fallback[:2], licence=fallback[2]),
                                        retry_after=retry), indent=2, ensure_ascii=False))
    else:
        wait = f" (retry after: {retry})" if retry else ""
        print(f"error: {message}{wait}\nsource: {fallback[0]}", file=sys.stderr)
    return code


def print_text(results: list, meta: dict, line) -> None:
    for result in results:
        print(line(result))
    count_line = f"{meta['returned']} of {meta['matched']} matching records"
    if meta["offset"]:
        count_line += f", from number {meta['offset'] + 1}"
    if meta.get("next_offset"):
        count_line += f". Next page: --offset {meta['next_offset']}"
    print(count_line)
    if meta["partial"]:
        print("PARTIAL ANSWER")
    for warning in meta["warnings"]:
        print(f"Note: {warning}")
    for source in meta.get("sources") or [meta]:
        gap = "" if source.get("checked", True) else " (NOT CHECKED)"
        print(f"Source: {source['publisher']}, {source['source_url']}{gap}")
    print(f"Licence: {meta['licence']}")
    print(f"Data date: {meta['latest_data']} ({meta['latest_data_meaning']}). "
          f"Retrieved: {meta['retrieved_at']}")
