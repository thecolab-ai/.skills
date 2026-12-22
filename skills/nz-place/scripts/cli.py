#!/usr/bin/env python3
"""NZ address, place name or point to coordinates and area codes. Keyless public layers."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

LINZ = "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
STATS = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/"
ADDRESS_LAYER = LINZ + "LINZ_NZ_Addresses/FeatureServer/0"
PLACE_LAYER = LINZ + "LINZ_NZ_Place_Names/FeatureServer/0"
ALLOWED_HOSTS = frozenset({"services.arcgis.com", "services2.arcgis.com"})
LICENCE = "CC BY 4.0"
LINZ_NAME = "Toitū Te Whenua LINZ"
STATS_NAME = "Stats NZ"
TIMEOUT = 20
MAX_BYTES = 8 * 1024 * 1024
SIMILAR_LIMIT = 20
MAX_LIMIT = 2000

# Only these source fields are ever requested or returned.
ADDRESS_FIELDS = (
    "address_id", "full_address", "unit", "address_number", "address_number_suffix",
    "address_number_high", "full_road_name", "road_name", "suburb_locality", "town_city",
    "territorial_authority", "address_lifecycle",
)
PLACE_FIELDS = ("name_id", "name", "status", "feat_type", "land_district", "territorial_authority")

# (area type, code field, name field, boundary year). The year is part of each source field name.
BOUNDARY_SETS: tuple[dict[str, Any], ...] = (
    {
        "name": "Meshblock Higher Geographies 2026",
        "url": STATS + "Meshblock_Higher_Geographies_2026/FeatureServer/0",
        "publisher": STATS_NAME,
        "areas": (
            ("meshblock", "MB2026_V1_00", None, 2026),
            ("sa1", "SA12026_V1_00", None, 2026),
            ("sa2", "SA22026_V1_00", "SA22026_V1_00_NAME", 2026),
            ("territorial_authority", "TA2026_V1_00", "TA2026_V1_00_NAME", 2026),
            ("regional_council", "REGC2025_V1_00", "REGC2025_V1_00_NAME", 2025),
            ("ward", "WARD2026_V1_00", "WARD2026_V1_00_NAME", 2026),
            ("maori_ward", "MWARD2026_V1_00", "MWARD2026_V1_00_NAME", 2026),
            ("community_or_local_board", "CB2026_V1_00", "CB2026_V1_00_NAME", 2026),
            ("land_or_water", "LANDWATER", "LANDWATER_NAME", 2026),
        ),
    },
    {
        "name": "Statistical Area 1 2023",
        "url": STATS + "Statistical_Area_1_2023/FeatureServer/0",
        "publisher": STATS_NAME,
        "areas": (("sa1", "SA12023_V1_00", None, 2023),),
    },
    {
        "name": "Statistical Area 2 2023",
        "url": STATS + "Statistical_Area_2_2023/FeatureServer/0",
        "publisher": STATS_NAME,
        "areas": (("sa2", "SA22023_V1_00", "SA22023_V1_00_NAME", 2023),),
    },
    {
        "name": "General Electorates 2025",
        "url": STATS + "General_Electorates_2025/FeatureServer/0",
        "publisher": "Representation Commission, Stats NZ",
        "areas": (("general_electorate", "GED2025_V1_00", "GED2025_V1_00_NAME", 2025),),
    },
    {
        "name": "Māori Electorates 2025",
        "url": STATS + "M%C4%81ori_Electorates_2025/FeatureServer/0",
        "publisher": "Representation Commission, Stats NZ",
        "areas": (("maori_electorate", "MED2025_V1_00", "MED2025_V1_00_NAME", 2025),),
    },
)

# Both spellings map to one short form, so "Mt Eden Rd" equals "Mount Eden Road".
SHORT = {
    "avenue": "ave", "av": "ave", "boulevard": "blvd", "close": "cl", "court": "ct",
    "crescent": "cres", "cr": "cres", "drive": "dr", "esplanade": "esp", "grove": "gr",
    "heights": "hts", "highway": "hwy", "lane": "ln", "mount": "mt", "parade": "pde",
    "place": "pl", "quay": "qy", "road": "rd", "saint": "st", "square": "sq", "street": "st",
    "terrace": "tce", "ter": "tce",
}
UNIT_WORDS = r"(?:unit|flat|apartment|apt|suite|shop|villa|townhouse)"
ADDRESS_RE = re.compile(
    rf"^(?:{UNIT_WORDS}\s*(?P<unit1>[a-z]?\d+[a-z]?|[a-z])\s*[,/\s]\s*)?"
    r"(?:(?P<unit2>[a-z0-9]+)\s*/\s*)?"
    r"(?P<number>\d{1,6})(?P<suffix>[a-z])?(?:\s*-\s*(?P<high>\d{1,6})(?P<high_suffix>[a-z])?)?[\s,]+(?P<rest>\S.*)$",
    re.IGNORECASE,
)
# Everything before the first real word: numbers, dashes, slashes and letters standing alone.
HEAD_RE = re.compile(rf"^(?:{UNIT_WORDS}(?![a-z]))?(?:[^a-z]|(?<![a-z])[a-z](?![a-z']))*", re.IGNORECASE)
DASH_UNIT_RE = re.compile(rf"^(?:{UNIT_WORDS}\s*)?(?P<unit>[a-z]?\d+[a-z]?|[a-z])\s*-\s*(?=\d)", re.IGNORECASE)


class CliError(Exception):
    def __init__(self, code: int, message: str, *, source_url: str = ADDRESS_LAYER,
                 publisher: str = LINZ_NAME, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.source_url = source_url
        self.publisher = publisher
        self.retry_after = retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CliError(2, message)


# Dashes and quotes that phones and documents swap in for "-" and "'".
PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d", "-"),
                       **dict.fromkeys("\u2018\u2019\u201b\u2032\u02b9\u02bb\u02bc\u02bd\u00b4\uff07`", "'")})


def fold(text: str) -> str:
    """Drop macrons and other accents; straighten quotes and dashes."""
    text = unicodedata.normalize("NFKD", text.translate(PLAIN))
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def tokens(text: str | None) -> list[str]:
    words = re.findall(r"[a-z0-9]+", fold(text or "").lower().replace("'", ""))
    out: list[str] = []
    for word in words:
        highway = re.fullmatch(r"sh(\d+[a-z]?)", word)
        if highway:
            out += ["sh", highway.group(1)]
            continue
        word = SHORT.get(word, word)
        if word == "hwy" and out and out[-1] == "state":
            out[-1] = "sh"
        else:
            out.append(word)
    return out


def arcgis(url: str, params: dict[str, Any], publisher: str) -> dict[str, Any]:
    full = url + "?" + urllib.parse.urlencode({"f": "json", **params})
    where = {"source_url": url.removesuffix("/query"), "publisher": publisher}
    try:
        data = nzfetch.fetch_json(full, timeout=TIMEOUT, max_bytes=MAX_BYTES,
                                  accept="application/json", allowed_hosts=ALLOWED_HOSTS)
    except nzfetch.RateLimited as exc:
        raise CliError(4, f"network error: rate limited by {publisher}: {exc}", retry_after=exc.retry_after, **where) from exc
    except nzfetch.Blocked as exc:
        raise CliError(4, f"network error: blocked by {publisher}: {exc}", **where) from exc
    except nzfetch.UnexpectedReply as exc:
        raise CliError(6, f"{publisher} layer has changed: {exc}", **where) from exc
    except nzfetch.FetchError as exc:
        raise CliError(5, f"network error: {publisher} layer could not be read: {exc}", **where) from exc
    if not isinstance(data, dict):
        raise CliError(6, f"{publisher} layer returned an unexpected format", **where)
    if data.get("error"):
        error = data["error"] if isinstance(data["error"], dict) else {}
        # ArcGIS answers 4xx when a layer or field no longer exists, and 5xx when it is struggling.
        code = 5 if isinstance(error.get("code"), int) and error["code"] >= 500 else 6
        raise CliError(code, f"{publisher} layer refused the query: {error.get('message')} {error.get('details')}", **where)
    return data


def rows(url: str, params: dict[str, Any], fields: tuple[str, ...], publisher: str) -> list[dict[str, Any]]:
    """All rows of one bounded query, limited to `fields`. Never returns a cut-off list."""
    data = arcgis(url + "/query", {"outFields": ",".join(fields), **params}, publisher)
    where = {"source_url": url, "publisher": publisher}
    if not isinstance(data.get("features"), list):
        raise CliError(6, f"{publisher} layer format changed: no feature list", **where)
    if data.get("exceededTransferLimit"):
        raise CliError(2, "too many records match; give a fuller address or name", **where)
    out = []
    for feature in data["features"]:
        attributes = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attributes, dict) or any(field not in attributes for field in fields):
            raise CliError(6, f"{publisher} layer format changed: expected fields are missing", **where)
        row = {field: attributes[field] for field in fields}
        if params.get("returnGeometry") == "true":
            geometry = feature.get("geometry")
            if geometry is None:  # some Gazetteer names have no location
                row["lat"] = row["lon"] = None
            elif isinstance(geometry, dict) and all(isinstance(geometry.get(axis), (int, float)) for axis in "xy"):
                row["lat"], row["lon"] = round(geometry["y"], 7), round(geometry["x"], 7)
            else:
                raise CliError(6, f"{publisher} layer format changed: a record has no usable point", **where)
        out.append(row)
    return out


def data_date(url: str, publisher: str) -> str | None:
    stamp = (arcgis(url, {}, publisher).get("editingInfo") or {}).get("dataLastEditDate")
    if not isinstance(stamp, (int, float)):
        return None
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# --- areas at a point -------------------------------------------------------

def areas_at(lat: float, lon: float) -> dict[str, Any]:
    """Every boundary set at a point. A set that fails is named, never dropped quietly."""
    sets, failures = [], []
    for spec in BOUNDARY_SETS:
        fields = tuple(f for _, code, name, _ in spec["areas"] for f in (code, name) if f)
        meta = provenance(spec["url"], spec["publisher"], licence=LICENCE)
        record = {"boundary_set": spec["name"], **meta}
        try:
            found = rows(spec["url"], {
                "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "false",
            }, fields, spec["publisher"])
        except CliError as exc:
            failures.append(exc)
            sets.append({**record, "status": "unavailable", "error": str(exc), "error_code": exc.code, "areas": []})
            continue
        areas: list[dict[str, Any]] = []
        for row in found:
            for kind, code, name, year in spec["areas"]:
                area = {"type": kind, "code": row[code], "name": row[name] if name else None, "boundary_year": year}
                if area not in areas:
                    areas.append(area)
        status = "outside" if not found else "found" if len(found) == 1 else "on_boundary"
        sets.append({**record, "status": status, "areas": areas})
    if len(failures) == len(BOUNDARY_SETS):
        raise failures[0]
    statuses = {s["status"] for s in sets}
    overall = "partial" if "unavailable" in statuses else "outside_all_areas" if statuses == {"outside"} else "complete"
    return {"areas_status": overall, "boundary_sets": sets}


# --- addresses --------------------------------------------------------------

def parse_address(text: str) -> dict[str, Any]:
    notes: list[str] = []
    clean = re.sub(r"\s+", " ", fold(text)).strip(" ,")
    if re.match(r"^(?:p\.?\s?o\.?\s*box|private bag)\b", clean, re.IGNORECASE):
        raise CliError(2, "PO boxes and private bags have no location; give a street address")
    level = re.match(r"^(?:level|floor)\s+\w+[\s,]+(?=.*\d)", clean, re.IGNORECASE)
    if level:
        notes.append(f"Ignored '{level.group(0).strip(' ,')}': the source has no floor levels.")
        clean = clean[level.end():]
    match = ADDRESS_RE.match(clean)
    if not match and "," in clean:
        building, rest = clean.split(",", 1)
        match = ADDRESS_RE.match(rest.strip())
        if match:
            notes.append(f"Ignored '{building}' before the street number.")
    if not match:
        raise CliError(2, "give a street number and road, for example '40 Gillies Avenue, Epsom'; use the place command for a place name")
    rest = match["rest"]
    # A postcode can sit anywhere after the road ("Gillies Avenue, 1023 Epsom"). No LINZ road name has a four-digit number.
    def drop(found: re.Match) -> str:
        before = tokens(rest[:found.start()])
        if not before or before[-1] == "sh":
            return found[0]
        notes.append(f"Ignored postcode {found[0]}: the source has no postcodes.")
        return " "

    rest = re.sub(r"(?<!\w)(?<!\d[-/])\d{4}(?!\w)(?![-/]\d)", drop, rest)
    # After the postcode is gone, because the country can stand on either side of it.
    rest = re.sub(r"[\W_]+(?:(?:new[\W_]+zealand|n[\W_]*z|aotearoa)(?!\w)[\W_]*)+$", "", rest, flags=re.IGNORECASE)
    typed = tokens(rest)
    if not typed:
        raise CliError(2, "give a road name after the street number")
    unit = match["unit1"] or match["unit2"]
    return {
        "number": int(match["number"]), "suffix": (match["suffix"] or "").upper(),
        "high": int(match["high"]) if match["high"] else None,
        "high_suffix": (match["high_suffix"] or "").upper(), "unit": (unit or "").upper(),
        "first_word": re.findall(r"[A-Za-z0-9']+", rest)[0], "tokens": typed, "notes": notes,
    }


def readings(text: str) -> list[dict[str, Any]]:
    """Every way to read the number. Councils write flat 2 at number 1 as "2 - 1 Green Street", and 30A as "30 A"."""
    clean = re.sub(r"\s+", " ", fold(text)).strip(" ,")
    head = HEAD_RE.match(clean)[0]
    joined = re.sub(r"(?<=\d)\s([a-z])(?=[\s,])", r"\1", head, flags=re.IGNORECASE) + clean[len(head):]
    spellings = [text, joined]
    for spelling in (clean, joined):
        dash = DASH_UNIT_RE.match(spelling)
        # "12-16" can be a range or flat 12 at number 16. Both are looked up, and a note says when the flat was found.
        if dash:
            spellings.append(f"{dash['unit']}/{spelling[dash.end():]}")
    out: list[dict[str, Any]] = []
    failure = None
    for spelling in spellings:
        try:
            parsed = parse_address(spelling)
        except CliError as exc:
            failure = failure or exc
            continue
        if not any(all(parsed[key] == other[key] for key in parsed if key != "notes") for other in out):
            out.append(parsed)
    if not out:
        raise failure
    return out


def describe_reading(parsed: dict[str, Any]) -> str:
    number = f"{parsed['number']}{parsed['suffix']}" + (f"-{parsed['high']}{parsed['high_suffix']}" if parsed["high"] else "")
    return f"unit or flat {parsed['unit']} at number {number}" if parsed["unit"] else f"number {number}"


def road_prefixes(parsed: dict[str, Any]) -> list[str]:
    """Spellings the source may use for the first word of the road."""
    first = parsed["tokens"][0]
    if first == "st":
        return ["St", "Saint", "Street"]
    if first == "mt":
        return ["Mt", "Mount"]
    if first == "sh":
        return ["State Highway"]
    word = parsed["first_word"].replace("'", "")
    if len(word) == 1 and word.isalpha():
        # "D Urville" and "O' Connell" as well as "A Street"
        return [f"{word} ", f"{word}''", *([word + parsed["tokens"][1]] if len(parsed["tokens"]) > 1 else [])]
    # An apostrophe left out can belong anywhere: D'Urville, O'Neill, Nor'East, Bacon's.
    options = [parsed["first_word"].replace("'", "''"), word]
    if word.isalpha():
        options += [f"{word[:at]}''{word[at:]}" for at in range(1, len(word))]
    return list(dict.fromkeys(options))


def road_length(typed: list[str], row: dict[str, Any]) -> int:
    """How many of the typed words are this row's road name; 0 when it is another road."""
    for name in (row["full_road_name"], row["road_name"]):
        road = tokens(name)
        if road and typed[:len(road)] == road:
            return len(road)
        if "'" in fold(name or ""):  # "D Urville" and "O' Connell" are D'Urville and O'Connell
            split = tokens(fold(name).replace("'", " "))  # word by word, because some words are shortened
            if typed[:len(split)] == split:
                return len(split)
            for count in range(1, len(typed) + 1):
                if "".join(typed[:count]) == "".join(road):
                    return count
    return 0


def uses_only(left: list[str], names: list[list[str]]) -> bool:
    """True when the leftover words are made up entirely of this address's own area names."""
    return not left or any(name and left[:len(name)] == name and uses_only(left[len(name):], names) for name in names)


def road_and_locality(typed: list[str], row: dict[str, Any]) -> tuple[bool, bool]:
    """(road matches, the rest of the text matches this row's suburb, town or council)."""
    names = [tokens(part) for field in ("suburb_locality", "town_city", "territorial_authority")
             for part in [row[field] or "", *(row[field] or "").split("/")]]
    names.append(tokens(re.sub(r"\s+(?:City|District|Territory)$", "", row["territorial_authority"] or "")))
    length = road_length(typed, row)
    return (True, uses_only(typed[length:], names)) if length else (False, False)


def typed_locality(typed: list[str], row: dict[str, Any]) -> bool:
    return len(typed) > road_length(typed, row)


def norm_unit(value: str | None) -> str:
    return re.sub(rf"^{UNIT_WORDS}\s*", "", value or "", flags=re.IGNORECASE).replace(" ", "").upper()


def high_suffix(row: dict[str, Any]) -> str:
    """The letter on the upper end of a range ("1A-7A"). The source gives it only in the full address."""
    found = re.search(rf"-\s*{row['address_number_high']}([A-Za-z])\b", row["full_address"] or "")
    return found[1].upper() if found else ""


def match_addresses(parsed: dict[str, Any], candidates: list[dict[str, Any]]) -> tuple[list, list]:
    """Split candidates into matches and near misses, without ever choosing between places."""
    groups: dict[tuple, dict[str, list]] = {}
    similar = []
    for row in candidates:
        road_ok, locality_ok = road_and_locality(parsed["tokens"], row)
        if not road_ok:
            continue
        if not locality_ok:
            similar.append(row)
            continue
        group = groups.setdefault((row["full_road_name"], row["suburb_locality"], row["town_city"],
                                   row["territorial_authority"]), {"exact": [], "variant": []})
        same_number = row["address_number"] == parsed["number"]
        exact = (same_number and norm_unit(row["unit"]) == parsed["unit"]
                 and (row["address_number_suffix"] or "").upper() == parsed["suffix"]
                 and row["address_number_high"] == parsed["high"] and high_suffix(row) == parsed["high_suffix"])
        group["exact" if exact else "variant"].append(row)
    bare = not parsed["unit"] and not parsed["suffix"] and parsed["high"] is None
    matches = []
    for group in groups.values():
        if group["exact"]:
            matches += [{**row, "match": "exact", "other_addresses_at_number": len(group["variant"])} for row in group["exact"]]
        elif bare:
            # The plain number isn't an address here, but its units, letters or number range are.
            matches += [{**row, "match": "unit, letter or range at this number"} for row in group["variant"]]
        else:
            similar += group["variant"]
    key = lambda row: (row["territorial_authority"] or "", row["full_address"] or "", row["address_id"])  # noqa: E731
    return sorted(matches, key=key), sorted(similar, key=lambda row: (row["unit"] is not None, *key(row)))


def cmd_address(args: argparse.Namespace) -> dict[str, Any]:
    asked = readings(args.text)
    clauses = []
    for parsed in asked:
        number = parsed["number"]
        roads = " OR ".join(f"full_road_name_ascii LIKE '{p}%'" for p in road_prefixes(parsed))
        clauses.append(f"(address_number={number} OR (address_number<{number} AND address_number_high>={number})) AND ({roads})")
    candidates = rows(ADDRESS_LAYER, {
        "where": clauses[0] if len(clauses) == 1 else " OR ".join(f"({clause})" for clause in clauses),
        "returnGeometry": "true", "outSR": 4326,
    }, ADDRESS_FIELDS, LINZ_NAME)
    matches, similar, used = [], [], []
    for reading in asked:
        found, near = match_addresses(reading, candidates)
        if found:
            used.append(reading)
        matches += [row for row in found if row["address_id"] not in {m["address_id"] for m in matches}]
        similar += [row for row in near if row["address_id"] not in {s["address_id"] for s in similar}]
    similar = [row for row in similar if row["address_id"] not in {m["address_id"] for m in matches}]
    # Near misses in the suburb or town asked for come first: only the first few are shown.
    similar.sort(key=lambda row: not any(road_and_locality(reading["tokens"], row)[1] for reading in asked))
    parsed = used[0] if used else asked[0]
    notes = parsed["notes"]
    if used and used != asked[:1]:
        notes.insert(0, "The number can be read more than one way. Matched as " + " and as ".join(describe_reading(r) for r in used)
                     + ". Confirm that is what was meant.")
    if not matches:
        notes.append("No LINZ address matches. This does not prove the address doesn't exist. LINZ suburb names can differ from "
                     "everyday ones: check 'similar', or leave the suburb out.")
    elif len(matches) == 1 and not typed_locality(parsed["tokens"], matches[0]):
        notes.append("No suburb or town was given. This is the only LINZ address with that number and road; confirm the town.")
    if any(row["address_lifecycle"] != "Current" for row in matches):
        notes.append("LINZ does not list every match as a current address: see address_lifecycle. A proposed address may not be built or in use.")
    return finish(args, "address", args.text, ADDRESS_LAYER, matches, similar, notes)


# --- place names ------------------------------------------------------------

def like_pattern(name: str) -> str:
    """The source's match is macron-sensitive, so vowels become single-character wildcards."""
    return re.sub(r"[aeiou]", "_", fold(name), flags=re.IGNORECASE).replace("'", "''")


def cmd_place(args: argparse.Namespace) -> dict[str, Any]:
    name = re.sub(r"\s*/\s*", "/", re.sub(r"\s+", " ", args.name).strip())
    if not re.fullmatch(r"[A-Za-z0-9 '()./,&-]{2,80}", fold(name)):
        raise CliError(2, "place name must be 2 to 80 letters, digits, spaces or ' ( ) . / , & -", source_url=PLACE_LAYER)
    wanted = tokens(name)
    spellings = {name}
    for short, full in (("Mt", "Mount"), ("St", "Saint")):
        spellings |= {re.sub(rf"\b{short}\b\.?", full, name, flags=re.IGNORECASE),
                      re.sub(rf"\b{full}\b", short, name, flags=re.IGNORECASE)}
    # Dual names are stored with and without spaces around the slash.
    spellings |= {spelling.replace("/", " / ") for spelling in spellings}
    patterns = sorted({like_pattern(spelling) for spelling in spellings})
    query = {"returnGeometry": "true", "outSR": 4326}
    # Dual names are stored as "Aoraki/Mount Cook" or "A / B"; either half counts as the name.
    found = rows(PLACE_LAYER, {"where": " OR ".join(
        " OR ".join(f"name LIKE '{form}'" for form in (p, f"{p}/%", f"{p} /%", f"%/{p}", f"%/ {p}")) for p in patterns), **query}, PLACE_FIELDS, LINZ_NAME)
    matches = [row for row in found
               if wanted in [tokens(row["name"]), *(tokens(part) for part in (row["name"] or "").split("/"))]]
    notes, similar = [], []
    if matches:
        notes.append("Coordinates are the Gazetteer's one point for the feature. For a town, river or park, areas elsewhere in it can differ.")
    else:
        notes.append("Not in the NZ Gazetteer under that name. It leaves out most huts, buildings, businesses and streets.")
    try:
        if min(len(re.sub(r"[^a-z0-9]", "", p.lower())) for p in patterns) < 2:
            raise CliError(2, "name too short")
        found = rows(PLACE_LAYER, {"where": " OR ".join(f"name LIKE '%{p}%'" for p in patterns), **query}, PLACE_FIELDS, LINZ_NAME)
        similar = [row for row in found if row not in matches
                   and f" {' '.join(wanted)} " in f" {' '.join(tokens(row['name']))} "]
    except CliError as exc:
        if exc.code != 2:
            raise
        notes.append("Longer names containing these words were not listed: there are too many.")
    key = lambda row: (row["name"] or "", row["territorial_authority"] or "", row["name_id"])  # noqa: E731
    return finish(args, "place", name, PLACE_LAYER, sorted(matches, key=key), sorted(similar, key=key), notes)


# --- shared output ----------------------------------------------------------

def finish(args: argparse.Namespace, kind: str, query: str, layer: str, matches: list, similar: list,
           notes: list[str]) -> dict[str, Any]:
    status = {0: "no_match", 1: "one_match"}.get(len(matches), "several_matches")
    shown = matches[:args.limit]
    if status == "one_match" and shown[0]["lat"] is None:
        shown[0].update({"areas_status": "unavailable", "boundary_sets": [], "areas_error": "the source gives no location for this name"})
    elif status == "one_match" and not args.no_areas:
        try:
            shown[0].update(areas_at(shown[0]["lat"], shown[0]["lon"]))
        except CliError as exc:
            shown[0].update({"areas_status": "unavailable", "boundary_sets": [], "areas_error": str(exc)})
    if status == "several_matches":
        notes.append("More than one match. Ask which is meant, then run point with its lat and lon. Don't pick one for the user.")
    meta = provenance(layer, LINZ_NAME, licence=LICENCE, latest_data=data_date(layer, LINZ_NAME))
    return {**result_envelope(shown, meta), "kind": kind, "query": query, "match_status": status,
            "total_matches": len(matches), "truncated": len(shown) < len(matches),
            "similar": similar[:SIMILAR_LIMIT], "total_similar": len(similar), "notes": notes}


def cmd_point(args: argparse.Namespace) -> dict[str, Any]:
    lat, lon = args.lat, args.lon
    if -48 <= lon <= -33 and 165 <= lat <= 179:
        raise CliError(2, "latitude and longitude look swapped: use --lat -36.87 --lon 174.77")
    if not (math.isfinite(lat) and math.isfinite(lon) and -55 <= lat <= -28 and (160 <= lon <= 180 or -180 <= lon <= -170)):
        raise CliError(2, "point is outside New Zealand; use WGS84 decimal degrees such as --lat -36.87 --lon 174.77")
    found = areas_at(lat, lon)
    notes = []
    if found["areas_status"] == "outside_all_areas":
        notes.append("No area contains this point. It is probably at sea beyond the mapped boundaries.")
    meta = provenance(BOUNDARY_SETS[0]["url"], STATS_NAME, licence=LICENCE)
    return {**result_envelope([{"lat": lat, "lon": lon, **found}], meta), "kind": "point", "notes": notes}


def render_areas(record: dict[str, Any]) -> None:
    for item in record.get("boundary_sets", []):
        if not item["areas"]:
            reason = "UNAVAILABLE: " + item["error"] if item["status"] == "unavailable" else "point is outside these boundaries"
            print(f"  {item['boundary_set']}: {reason}")
        for area in item["areas"]:
            edge = " (point is on a boundary)" if item["status"] == "on_boundary" else ""
            print(f"  {area['type']} ({area['boundary_year']}): {area['code']} {area['name'] or ''}".rstrip() + edge)
    if record.get("areas_status") in ("partial", "unavailable"):
        print("  INCOMPLETE: some area codes could not be fetched" + (f": {record['areas_error']}" if "areas_error" in record else ""))


def describe(row: dict[str, Any]) -> str:
    where = "no location in the source" if row["lat"] is None else f"{row['lat']}, {row['lon']}"
    if "full_address" in row:
        extra = "" if row["address_lifecycle"] == "Current" else f" [{row['address_lifecycle']}]"
        if row.get("match", "exact") != "exact":
            extra += f" [{row['match']}]"
        if row.get("other_addresses_at_number"):
            extra += f" [plus {row['other_addresses_at_number']} with units or letters at this number]"
        return f"{row['full_address']} ({row['territorial_authority'] or 'council not stated'}){extra}: {where}"
    return f"{row['name']} ({row['feat_type']}, {row['territorial_authority'] or row['land_district'] or 'area not stated'}; {row['status']}): {where}"


def render(payload: dict[str, Any]) -> None:
    if payload["kind"] == "point":
        record = payload["results"][0]
        print(f"Areas at {record['lat']}, {record['lon']}")
        render_areas(record)
    else:
        count = payload["total_matches"]
        print(f"{payload['query']}: {'no match' if not count else 'one match' if count == 1 else f'{count} matches, none chosen'}")
        for row in payload["results"]:
            print(f"- {describe(row)}")
            render_areas(row)
        if payload["truncated"]:
            print(f"Showing {len(payload['results'])} of {count}; raise --limit for the rest")
        if payload["similar"] and count != 1:
            print(f"Similar, not matched ({len(payload['similar'])} of {payload['total_similar']}):")
            for row in payload["similar"]:
                print(f"- {describe(row)}")
    for note in payload["notes"]:
        print(f"Note: {note}")
    meta = payload["meta"]
    print(f"Source: {meta['publisher']}, {meta['source_url']}, {meta['licence']}; data edited {meta.get('latest_data', 'see boundary years')}; retrieved {meta['retrieved_at']}")


def limit_value(raw: str) -> int:
    if not raw.isdigit() or not 1 <= int(raw) <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"--limit must be 1 to {MAX_LIMIT}")
    return int(raw)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="NZ address, place name or point to coordinates and area codes")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func, field, text in (
        ("address", cmd_address, "text", "find a street address, for example '40 Gillies Avenue, Epsom'"),
        ("place", cmd_place, "name", "find a place in the NZ Gazetteer, for example 'Whakapapa Village'"),
    ):
        command = sub.add_parser(name, help=text)
        command.add_argument(field, help=text)
        command.add_argument("--limit", type=limit_value, default=100, help="most matches to print (the total is always given)")
        command.add_argument("--no-areas", action="store_true", help="coordinates only; skip the area lookups")
        command.add_argument("--json", action="store_true", help="emit JSON")
        command.set_defaults(func=func)
    point = sub.add_parser("point", help="area codes at a WGS84 point")
    point.add_argument("--lat", type=float, required=True)
    point.add_argument("--lon", type=float, required=True)
    point.add_argument("--json", action="store_true", help="emit JSON")
    point.set_defaults(func=cmd_point)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        payload = args.func(args)
    except CliError as exc:
        if "--json" in argv:
            meta = provenance(exc.source_url, exc.publisher, licence=LICENCE)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-place: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        render(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
