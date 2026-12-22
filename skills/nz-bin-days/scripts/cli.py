#!/usr/bin/env python3
"""Council kerbside collection days for a New Zealand address."""
from __future__ import annotations

import argparse
import html
import http.client
import json
import math
import pathlib
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from councils import COUNCILS, HAWKES_BAY_PROPERTIES, LINZ_LAYER, OTHER_SKILLS  # noqa: E402
from holidays import holidays_between  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SKILL = "nz-bin-days"
LINZ_PUBLISHER = "Toitū Te Whenua Land Information New Zealand"
LINZ_LICENCE = "CC BY 4.0"
NZ_TZ = ZoneInfo("Pacific/Auckland")
TIMEOUT = 15
MAX_ADDRESSES = 2000
STALE_LAYER_DAYS = 365
ROAD_SEARCH_METRES = 100
COUNCIL_MATCH_METRES = 200

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
SHORT = {
    "street": "st", "saint": "st", "road": "rd", "avenue": "ave", "av": "ave", "drive": "dr", "place": "pl",
    "crescent": "cres", "cr": "cres", "terrace": "tce", "ter": "tce", "lane": "ln", "court": "ct", "close": "cl",
    "highway": "hwy", "parade": "pde", "boulevard": "blvd", "mount": "mt", "grove": "gr", "square": "sq",
    "north": "n", "nth": "n", "south": "s", "sth": "s", "east": "e", "west": "w",
}
ROAD_SUFFIXES = {"n", "s", "e", "w", "extension", "upper", "lower"}
WIDE_WORDS = {"new", "zealand", "nz", "aotearoa", "city", "district"}


class SourceError(Exception):
    def __init__(self, code: int, message: str, *, url: str, publisher: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.url, self.publisher, self.retry_after = code, url, publisher, retry_after


class InputError(ValueError):
    pass


class UnconfirmedAddress(Exception):
    """The council's answer could not be shown to be about this address. The text says what it named."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def nz_today() -> date:
    return datetime.now(NZ_TZ).date()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# Dashes and quotes that phones and documents swap in for "-" and "'".
PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d", "-"),
                       **dict.fromkeys("\u2018\u2019\u201b\u2032\u02b9\u02bb\u02bc\u02bd\u00b4\uff07`", "'")})


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").translate(PLAIN))
    return "".join(c for c in text if not unicodedata.combining(c)).lower().replace("'", "")


def tokens(value: Any) -> list[str]:
    words = re.findall(r"[a-z0-9/]+(?:-[a-z0-9]+)*", fold(value))
    return [SHORT.get(word, word) for word in words]


def clean(value: Any) -> str | None:
    text = re.sub(r"\s+", " ", str(value)).strip() if value is not None else ""
    return text or None


# --- network ---------------------------------------------------------------


def request(url: str, publisher: str, *, form: dict[str, Any] | None = None, as_json: bool = True, missing_text: str | None = None) -> Any:
    """Fetch once. Error messages name the host only, so an address never reaches a log."""
    host = urllib.parse.urlsplit(url).hostname
    base = url.split("?")[0]
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    try:
        fetch = nzfetch.fetch_json if as_json else nzfetch.fetch_text
        return fetch(url, data=data, timeout=TIMEOUT)
    except nzfetch.RateLimited as exc:
        raise SourceError(4, f"{host} is rate-limiting requests; try again later", url=base, publisher=publisher, retry_after=exc.retry_after) from None
    except nzfetch.Blocked:
        raise SourceError(4, f"{host} blocked this request; some council sites refuse connections from outside New Zealand", url=base, publisher=publisher) from None
    except nzfetch.FetchError as exc:
        cause = exc.__cause__
        if missing_text and isinstance(cause, urllib.error.HTTPError) and cause.code == 404:
            try:
                reply = nzfetch.error_reply(exc).decode("utf-8", "replace")
            except (OSError, http.client.HTTPException):
                raise SourceError(5, f"{host} stopped answering partway through its reply; try again later", url=base, publisher=publisher) from None
            if missing_text in reply:
                return None
        status = re.search(r"HTTP \d{3}", str(exc))
        if isinstance(exc, nzfetch.UnexpectedReply):
            what = f"rejected the request ({status.group(0)})" if status else "returned something other than JSON"
            raise SourceError(6, f"{host} {what}; the service may have changed", url=base, publisher=publisher) from None
        raise SourceError(5, f"{host} is unavailable ({status.group(0) if status else 'network error or timeout'})", url=base, publisher=publisher) from None


def arcgis_query(layer: str, publisher: str, fields: list[str], **params: Any) -> list[dict[str, Any]]:
    form = {"f": "json", "outFields": ",".join(fields), "returnGeometry": "false", **params}
    payload = request(layer + "/query", publisher, form=form)
    if isinstance(payload, dict) and payload.get("error"):
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        raise SourceError(5 if isinstance(code, int) and code >= 500 else 6, f"the {publisher} map layer rejected the query (code {code}); its fields may have changed", url=layer, publisher=publisher)
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise SourceError(6, f"the {publisher} map layer returned an unexpected format", url=layer, publisher=publisher)
    if payload.get("exceededTransferLimit"):
        raise SourceError(6, f"the {publisher} map layer returned only part of the matches; give a more exact address", url=layer, publisher=publisher)
    for feature in payload["features"]:
        attributes = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attributes, dict) or any(field not in attributes for field in fields):
            raise SourceError(6, f"the {publisher} map layer is missing expected fields", url=layer, publisher=publisher)
    return payload["features"]


# --- address matching ------------------------------------------------------

ADDRESS_FIELDS = [
    "address_id", "full_address", "full_address_number", "full_road_name_ascii", "suburb_locality_ascii",
    "town_city_ascii", "territorial_authority", "territorial_authority_ascii",
    "address_lifecycle",
]


UNIT_WORDS = r"(?:flat|unit|apartment|apt)"
# Everything before the first real word: numbers, dashes, slashes and letters standing alone.
HEAD_RE = re.compile(rf"(?:{UNIT_WORDS}(?![a-z]))?(?:[^a-z]|(?<![a-z])[a-z](?![a-z]))*")
DASH_UNIT_RE = re.compile(rf"(?:{UNIT_WORDS}\s*)?(?P<unit>[a-z]?\d+[a-z]?|[a-z])\s*-\s*(?=\d)")


def readings(query: str) -> list[tuple[str, int, list[str]]]:
    """Every way to read the number. Councils write flat 2 at number 1 as "2 - 1 Green Street", and 30A as "30 A"."""
    text = re.sub(r"\s+", " ", fold(query)).strip(" ,")
    head = HEAD_RE.match(text)[0]
    joined = re.sub(r"(?<=\d)\s([a-z])(?=[\s,])", r"\1", head) + text[len(head):]
    spellings = [text, joined]
    for spelling in (text, joined):
        dash = DASH_UNIT_RE.match(spelling)
        # "12-16" can be a range or flat 12 at number 16. Both are looked up, and a note says when the flat was found.
        if dash:
            spellings.append(f"{dash['unit']}/{spelling[dash.end():]}")
    out: list[tuple[str, int, list[str]]] = []
    failure = None
    for spelling in spellings:
        try:
            reading = split_address(spelling)
        except InputError as exc:
            failure = failure or exc
            continue
        if reading not in out:
            out.append(reading)
    if not out:
        raise failure
    return out


def split_address(query: str) -> tuple[str, int, list[str]]:
    """Return (full number, street number, remaining words)."""
    text = fold(query).strip()
    unit = re.match(rf"{UNIT_WORDS}\s+(\w+)[\s,/]+(?=\d)", text)
    if unit:
        text = f"{unit.group(1)}/{text[unit.end():]}"
    # LINZ writes these roads in full: "SH2" and "SH 2" are "State Highway 2".
    text = re.sub(r"(?<=[\s,])(?:sh|state\s+(?:highway|hwy))[\s-]*(\d+[a-z]?)\b", r"state highway \1", text)
    text = re.sub(r"\bn[\W_]+z\b", "nz", text)
    match = re.match(r"((?:\w+\s*/\s*)?(\d+)[a-z]?(?:\s*-\s*\d+[a-z]?)?)\b[\s,]+(.+)", text)
    if not match:
        raise InputError("give a street number and road, for example: 9 Richmond Avenue, Taupō")
    words = [w for w in tokens(match.group(3)) if not re.fullmatch(r"\d{4}", w)]
    if not words:
        raise InputError("give a road name as well as a number")
    return re.sub(r"\s", "", match.group(1)), int(match.group(2)), words


def postcode_note(query: str) -> str:
    """LINZ addresses have no postcode, so one that was typed is dropped. Say so wherever it was written."""
    text = fold(query).strip()
    after_number = text[len(HEAD_RE.match(text)[0]):]  # "Flat 2, 1000 Main Road" has a street number, not a postcode
    dropped = [w for w in tokens(after_number) if re.fullmatch(r"\d{4}", w)]
    return f"The postcode you gave ({dropped[-1]}) was not checked." if dropped else ""


def lifecycle_note(record: dict[str, Any]) -> str:
    """A text search only finds current addresses, but an address_id can be for any."""
    state = record["lifecycle"]
    if state == "Current":
        return ""
    return f"LINZ lists this address as {str(state or 'unknown').lower()}, not current, so it may not be built or in use."


def address_record(feature: dict[str, Any]) -> dict[str, Any]:
    a, g = feature["attributes"], feature.get("geometry") or {}
    try:
        lon, lat = float(g["x"]), float(g["y"])
    except (KeyError, TypeError, ValueError):
        raise SourceError(6, "the LINZ address layer returned an address without a location", url=LINZ_LAYER, publisher=LINZ_PUBLISHER) from None
    return {
        "address": a["full_address"], "address_id": a["address_id"], "council": a["territorial_authority"],
        "number": fold(a["full_address_number"]), "road": a["full_road_name_ascii"] or "",
        "places": [a["suburb_locality_ascii"], a["town_city_ascii"]], "council_key": a["territorial_authority_ascii"],
        "lon": lon, "lat": lat, "lifecycle": a["address_lifecycle"],
    }


def road_starts(words: list[str]) -> list[str]:
    """Spellings LINZ may use for the start of the road, ready for a query."""
    first, second = (re.sub(r"[^a-z0-9-]", "", word) for word in [*words, ""][:2])
    # Abbreviations are expanded, so "mt" also searches "Mount" and "st" also searches "Saint".
    starts = {long for long, short in SHORT.items() if short == first}
    if len(first) == 1 and first.isalpha():
        starts |= {f"{first} ", f"{first}''", first + second}  # "D Urville" and "O' Connell" as well as "A Street"
    else:
        starts.add(first)
    if first.isalpha():
        # LINZ keeps apostrophes, and one left out can belong anywhere: D'Urville, O'Neill, Nor'East.
        starts |= {f"{first[:at]}''{first[at:]}" for at in range(1, len(first))}
    return sorted(start.upper() for start in starts)


def road_length(words: list[str], name: str) -> int:
    """How many of the typed words are this road's name; 0 when it is another road."""
    road = tokens(name)
    if road and words[: len(road)] == road:
        return len(road)
    if "'" in name.translate(PLAIN):  # "D Urville" and "O' Connell" are D'Urville and O'Connell
        split = tokens(name.translate(PLAIN).replace("'", " "))  # "Nor East" is Nor'East, though "east" is shortened to "e"
        if words[: len(split)] == split:
            return len(split)
        for count in range(1, len(words) + 1):
            if "".join(words[:count]) == "".join(road):
                return count
    return 0


def find_addresses(query: str) -> tuple[str, list[dict[str, Any]], str]:
    """Return ("exact"|"near", addresses, note on how the number was read). Never narrows several matches to one."""
    asked = readings(query)
    tests = []
    for _, street_number, words in asked:
        roads = " OR ".join(f"UPPER(full_road_name_ascii) LIKE '{start}%'" for start in road_starts(words))
        tests.append(f"(address_number = {street_number} AND ({roads}))")
    features = arcgis_query(
        LINZ_LAYER, "LINZ", ADDRESS_FIELDS,
        where=f"address_lifecycle = 'Current' AND ({' OR '.join(tests)})",
        returnGeometry="true", outSR=4326, resultRecordCount=MAX_ADDRESSES,
    )
    exact, near, used = {}, {}, []
    records = [address_record(feature) for feature in features]
    for number, _, words in asked:
        for record in records:
            length = road_length(words, record["road"])
            if not length:
                continue
            rest = [w for w in words[length:] if w not in WIDE_WORDS]
            in_place = all(_place_has(record, word) for word in rest)
            if in_place and record["number"] == number:
                exact[record["address_id"]] = record
                used += [number] if number not in used else []
            else:
                near[record["address_id"]] = record
    note = ""
    if used and used != [asked[0][0]]:
        note = f"The number can be read more than one way. It was read as {' and as '.join(used)}; confirm that is what was meant."
    chosen = (exact or near).values()
    return ("exact" if exact else "near"), sorted(chosen, key=lambda r: (str(r["council"]), r["address"], r["address_id"])), note


def _place_has(record: dict[str, Any], word: str) -> bool:
    return any(word in tokens(part) for part in [*record["places"], record["council_key"]])


def address_by_id(address_id: int) -> dict[str, Any]:
    features = arcgis_query(LINZ_LAYER, "LINZ", ADDRESS_FIELDS, where=f"address_id = {address_id}", returnGeometry="true", outSR=4326)
    if len(features) != 1:
        raise InputError("no single LINZ address has that --address-id; run lookup again")
    return address_record(features[0])


def public_address(record: dict[str, Any]) -> dict[str, Any]:
    council = record["council"]
    coverage = "covered" if council_key(record) in COUNCILS else "other_skill" if council in OTHER_SKILLS else "not_covered"
    return {"address": record["address"], "address_id": record["address_id"], "council": council, "coverage": coverage}


def council_key(record: dict[str, Any]) -> str:
    return record["council_key"] or ""


def other_road(record: dict[str, Any], after: list[str]) -> bool:
    """Whether the words after the road make it another road: "Main Road North", but not "West Coast Road West Melton"."""
    return bool(after) and after[0] in ROAD_SUFFIXES and not describes({word for word in after if not word.isdigit()}, record)


def same_street_address(record: dict[str, Any], council_text: str) -> bool:
    text = tokens(re.sub(r"\([^)]*\)", " ", council_text))
    wanted = [record["number"], *tokens(record["road"])]
    return text[: len(wanted)] == wanted and not other_road(record, text[len(wanted):])


def council_numbers(record: dict[str, Any], text: str) -> list[str]:
    """The street numbers a council record gives on this road, or none if it is for another road.

    "3 - 10B George Street" is unit 3 at 10B, so it reads as 3/10B. "1/349 & 329 West Melton Road" has two.
    """
    parts, road = tokens(re.sub(r"^\s*(\w+)\s+-\s+(?=\d)", r"\1/", text or "")), tokens(record["road"])
    for at in range(1, len(parts) - len(road) + 1):
        if parts[at : at + len(road)] == road:
            numbers = parts[:at]
            return numbers if all(re.search(r"\d", n) for n in numbers) and not other_road(record, parts[at + len(road):]) else []
    return []


def same_street_number(record: dict[str, Any], text: str) -> bool:
    """The same street number and road, whatever the unit."""
    return record["number"].lower().split("/")[-1] in {n.split("/")[-1] for n in council_numbers(record, text)}


def same_street_rows(record: dict[str, Any], rows: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    """The rows for this address. Refuses when the council lists only a flat, letter or range at the same street number."""
    found = [row for row in rows if same_street_address(record, row[field])]
    if not found:
        ours = int(re.findall(r"\d+", record["number"].split("/")[-1])[0])
        close = set()
        for row in rows:
            for number in council_numbers(record, row[field]):
                digits = [int(d) for d in re.findall(r"\d+", number.split("/")[-1])]
                if digits and min(digits) <= ours <= max(digits):
                    close.add(str(clean(row[field])))
        if close:
            raise UnconfirmedAddress(f"the council does not list this exact address, only {'; '.join(sorted(close)[:6])}")
    return found


def names_this_address(record: dict[str, Any], text: str) -> bool:
    """Whether a council record is for this address, or its whole street number. A flat does not stand for the whole."""
    ours = record["number"].lower()
    return bool({ours, ours.split("/")[-1]} & set(council_numbers(record, text)))


def metres(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371000 * math.hypot(x, math.radians(lat2 - lat1))


# --- council sources -------------------------------------------------------


def weekdays_in(text: Any) -> list[int]:
    found = re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*", fold(text))
    return sorted({[d[:3].lower() for d in DAYS].index(day) for day in found})


def iso_day(value: Any, where: tuple[str, str]) -> date:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise SourceError(6, f"{where[1]} returned a collection date in an unexpected format", url=where[0], publisher=where[1]) from None


def says_none(text: Any) -> bool:
    """The council's own words for no service, such as "NO RUBBISH COLLECTION AVAILABLE." """
    words = fold(text).strip()
    return bool(re.match(r"no\b[^.]*\b(?:collections?|services?)\b", words)) and not re.search(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b", words)


def collection(what: str, day_text: Any, *, dates: list[tuple[date, str | None]] | None = None, details: dict[str, Any] | None = None, council_address: str | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"what": what, "regular_day": clean(day_text), "_dates": dates}
    if not dates and says_none(day_text):
        item.update(regular_day=None, available=False, council_text=clean(day_text))
    if details:
        item["details"] = details
    if council_address:
        item["council_address"] = clean(council_address)
    return item


def from_hamilton(record: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> list[dict[str, Any]]:
    where = (cfg["url"], name)
    query = {"address_string": f"{record['number'].upper()} {record['road']}"}
    rows = request(cfg["url"] + "?" + urllib.parse.urlencode(query), name, missing_text="No schedule found for address")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise SourceError(6, f"{name} returned an unexpected format", url=where[0], publisher=name)
    found = []
    for row in rows:
        if not isinstance(row, dict) or not {"Address", "RedBin", "YellowBin", "CollectionDay"} <= row.keys():
            raise SourceError(6, f"{name} is missing expected fields", url=where[0], publisher=name)
    for row in confirmed_rows(record, same_street_rows(record, rows, "Address"), "Address"):
        number = row["CollectionDay"]
        if number not in range(1, 8):
            raise SourceError(6, f"{name} returned an unexpected collection day", url=where[0], publisher=name)
        for field, label in (("RedBin", "Red bin (rubbish)"), ("YellowBin", "Yellow bin (recycling)")):
            if row[field]:
                found.append(collection(label, DAYS[number - 1], dates=[(iso_day(row[field], where), None)], council_address=row["Address"]))
    return found


def from_waikato(record: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> list[dict[str, Any]]:
    where = (cfg["url"], name)
    query = {"address": f"{record['number'].upper()} {record['road']}"}
    rows = request(cfg["url"] + "?" + urllib.parse.urlencode(query), name)
    if not isinstance(rows, list) or not all(isinstance(r, dict) and "address" in r and isinstance(r.get("collections"), list) for r in rows):
        raise SourceError(6, f"{name} returned an unexpected format", url=where[0], publisher=name)
    rows = confirmed_rows(record, same_street_rows(record, rows, "address"), "address")
    found = []
    for row in rows:
        for entry in row["collections"]:
            if not isinstance(entry, dict) or not {"collectionDay", "nextDate"} <= entry.keys():
                raise SourceError(6, f"{name} is missing expected fields", url=where[0], publisher=name)
            found.append(collection("Kerbside collection", entry["collectionDay"], dates=[(iso_day(entry["nextDate"], where), None)], council_address=row["address"]))
    return found


def place_words(record: dict[str, Any], text: str) -> set[str]:
    """What the council wrote after the street, without postcodes."""
    street = len([record["number"], *tokens(record["road"])])
    return {word for word in tokens(text)[street:] if not word.isdigit()}


def postcodes(text: str) -> set[str]:
    return set(re.findall(r"\b\d{4}$", text.strip()))


def describes(words: set[str], record: dict[str, Any]) -> bool:
    """Whether every place word belongs to this address. "Clive Hastings" does not describe Mahora, Hastings."""
    places = [set(tokens(place)) for place in record["places"] if place]
    return not words or (words <= set().union(*places) and any(place <= words for place in places))


def same_street_elsewhere(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Other LINZ addresses in this council with the same number and road, in another place."""
    quoted = [value.replace("'", "''") for value in (record["number"].upper(), record["road"], council_key(record))]
    features = arcgis_query(
        LINZ_LAYER, "LINZ", ADDRESS_FIELDS, returnGeometry="true", outSR=4326,
        where="full_address_number = '{}' AND full_road_name_ascii = '{}' AND territorial_authority_ascii = '{}' AND address_lifecycle = 'Current'".format(*quoted),
    )
    street = (record["number"], tokens(record["road"]))
    return [r for r in map(address_record, features) if (r["number"], tokens(r["road"])) == street and r["places"] != record["places"]]


def confirmed_rows(record: dict[str, Any], rows: list[dict[str, Any]], field: str, by_location: Callable[..., list[dict[str, Any]]] | None = None) -> list[dict[str, Any]]:
    """Keep the council rows shown to be this address; refuse if there are rows but none can be.

    Many roads share a name, so the street alone is never enough. A row is accepted when
    its place words all belong to this address and fit no other address with the same
    number and road. Otherwise only the council's own map of this location can decide.
    """
    if not rows:
        return []
    words = {id(r): place_words(record, r[field]) for r in rows}
    ours = [r for r in rows if describes(words[id(r)], record)]
    suburb = set(tokens(record["places"][0]))
    named = [r for r in ours if suburb and suburb <= words[id(r)]]
    chosen = named or ours
    if chosen:
        others = [r for r in rows if r not in chosen]
        namesakes = same_street_elsewhere(record)
        # Each namesake must either have its own row or clearly not fit the chosen one.
        clear = all(
            any(words[id(r)] and describes(words[id(r)], n) for r in others) or not any(describes(words[id(r)], n) for r in chosen)
            for n in namesakes
        )
        # A town name or nothing at all is weaker. "HASTINGS" beside "PAKI PAKI HASTINGS" could be either place.
        if not named:
            clear = clear and len({tuple(tokens(r[field])) for r in chosen}) == 1
            clear = clear and all(not words[id(chosen[0])] <= words[id(r)] or any(describes(words[id(r)], n) for n in namesakes) for r in others)
        if clear and not by_location:
            return chosen
        # The same text can stand for two properties, so where there is a map it must agree as well.
        if clear and (found := by_location(record, chosen, field, known_text=True)):
            return found
    found = by_location(record, rows, field) if by_location else []
    if not found:
        listed = "; ".join(sorted({str(clean(r[field])) for r in rows})[:6])
        mapped = f"; its property map shows {'; '.join(record['mapped'][:6])} here" if record.get("mapped") else ""
        raise UnconfirmedAddress(f"the council lists this street and number as {listed}, which could not be matched to this address{mapped}")
    record["note"] = f"The council lists this address as {clean(found[0][field])}. Its property map shows that property at this location."
    return found


def hawkes_bay_by_location(record: dict[str, Any], rows: list[dict[str, Any]], field: str, known_text: bool = False) -> list[dict[str, Any]]:
    """Rows for the property the councils' own map shows at this LINZ point.

    The address text and the legal description must both match, because the council gives
    two properties the same text ("1826 State Highway 2 HAWKES BAY"). A missing description confirms nothing.
    With known_text the row's text already fits this address, so the map need only show the same number and road on
    the same legal description. Flats can share one parcel, so one flat may confirm another, but not the plain street
    number. Napier's search gives no legal description or
    suburb, so there the map's own address must fit instead, and another flat there does not.
    """
    here = [f["attributes"] for f in arcgis_query(
        HAWKES_BAY_PROPERTIES, "Hastings District Council", ["PropertyAddress", "LegalDescription"],
        geometry=f"{record['lon']},{record['lat']}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
    )]
    on_map = same_street_number if "/" in record["number"] else names_this_address
    record["mapped"] = sorted({str(clean(p["PropertyAddress"])) for p in here if p["PropertyAddress"]})
    found = []
    for row in rows:
        text, legal = tokens(row[field]), tokens(row.get("legal_description"))
        if known_text and "legal_description" not in row:
            if any(names_this_address(record, p["PropertyAddress"]) and describes(place_words(record, clean(p["PropertyAddress"])), record) for p in here):
                found.append(row)
        elif legal and any(tokens(p["LegalDescription"]) == legal and (tokens(p["PropertyAddress"]) == text or known_text and on_map(record, p["PropertyAddress"])) for p in here):
            found.append(row)
    return found


def from_wbop(record: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> list[dict[str, Any]]:
    where = (cfg["url"], name)
    text = request(cfg["search"], name, form={"term": f"{record['number'].upper()} {record['road']}"}, as_json=False)
    if "AddressSearchResponse" not in text:
        raise SourceError(6, f"{name} address search returned an unexpected format", url=cfg["search"], publisher=name)
    listed = []
    for block in re.findall(r"(?s)<AddressSearchResult>\s*<ValuationId>.*?</AddressSearchResult>", text.replace("<AddressSearchResult><AddressSearchResult>", "<AddressSearchResult>")):
        ref, place = re.search(r"<ValuationId>([^<]+)<", block), re.search(r"<LocationText>([^<]+)<", block)
        if not ref or not place:
            raise SourceError(6, f"{name} address search is missing expected fields", url=cfg["search"], publisher=name)
        listed.append({"ref": ref.group(1), "place": html.unescape(place.group(1))})
    ids = list(dict.fromkeys(row["ref"] for row in same_street_rows(record, listed, "place")))
    if len(ids) > 6:
        raise SourceError(6, f"{name} lists too many properties at this address to check safely", url=cfg["search"], publisher=name)
    found, others = [], set()
    for ref in ids:
        raw = request(cfg["url"], name, form={"term": ref}, as_json=False)
        start = raw.find('{"GetRefuseInformation')
        try:
            result = json.loads(raw[start:])["GetRefuseInformationByValuationResponse"]["GetRefuseInformationByValuationResult"]
            if result["ValuationFound"] != "true":
                continue
            # A property with no bins has this message in place of the list.
            if "ServiceConnectionList" not in result and "no active service connections" in fold(result.get("Message")):
                continue
            for service in as_list((result["ServiceConnectionList"] or {}).get("ServiceConnection")):
                near = metres(record["lon"], record["lat"], float(service["Long"]), float(service["Lat"])) <= COUNCIL_MATCH_METRES
                if not near or service["ValuationId"] != ref or not same_street_address(record, str(service["Address"])):
                    others.add(str(clean(service["Address"])))
                    continue
                for entry in as_list((service["BinInfo"] or {}).get("Bin")):
                    day = iso_day(entry["NextPickupDate"], where)
                    label = f"{entry['BinType']} ({entry['Colour']} {entry['ReceptacleType']})".replace("  ", " ")
                    weekday = DAYS[(int(service["WeekDay"]) - 2) % 7]
                    found.append(collection(label, weekday, dates=[(day, None)], details={"frequency": {"w": "weekly", "f": "fortnightly"}.get(entry["Frequency"], entry["Frequency"])}, council_address=service["Address"]))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise SourceError(6, f"{name} returned an unexpected format", url=where[0], publisher=name) from None
    if others and not found:
        raise UnconfirmedAddress(f"the council's collection answer was for {'; '.join(sorted(others)[:6])}, not shown to be at this address")
    return found


def as_list(value: Any) -> list[Any]:
    return [] if value in (None, "") else value if isinstance(value, list) else [value]


def same_answer(record: dict[str, Any], asked: str, answered: str) -> bool:
    """Whether the collection reply is about the search row it was asked for. The two services can disagree."""
    if not same_street_address(record, answered) or (postcodes(asked) and postcodes(answered) and postcodes(asked) != postcodes(answered)):
        return False
    if place_words(record, asked) == place_words(record, answered):
        return True
    try:
        return bool(confirmed_rows(record, [{"answered": answered}], "answered"))
    except UnconfirmedAddress:
        return False


def from_hawkes_bay(record: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> list[dict[str, Any]]:
    search = "https://data.napier.govt.nz/regional/shared/widgets/propertysearch/do_search.php"
    query = {"search": f"{record['number'].upper()} {record['road']}", "council": cfg["code"], "type": "address"}
    rows = request(search + "?" + urllib.parse.urlencode(query), name)
    if not isinstance(rows, list) or not all(isinstance(r, dict) and "value" in r for r in rows):
        raise SourceError(6, f"{name} property search returned an unexpected format", url=search, publisher=name)
    for row in rows:
        # Only the valuation number is dropped: any other bracketed text may name a place.
        row["_place"] = str(row.get("property_location") or row["value"]).strip().removesuffix(f"({row.get('valuation_id')})").strip()
    rows = confirmed_rows(record, same_street_rows(record, rows, "_place"), "_place", hawkes_bay_by_location)
    if len(rows) > 6:
        raise SourceError(6, f"{name} lists too many properties at this address to check safely", url=search, publisher=name)
    found = []
    for row in rows:
        ids = {"v": row.get("valuation_id"), "s": row.get("sufi_id"), "r": row.get("ra_unique_id")}
        if not all(ids.values()):
            raise SourceError(6, f"{name} property search is missing expected fields", url=search, publisher=name)
        reply = request(cfg["url"] + "?" + urllib.parse.urlencode(ids), name)
        page = reply.get("html") if isinstance(reply, dict) and reply.get("success") is True else None
        place = re.search(r'data-property_location="([^"]*)"', page or "")
        # An unknown property answers "No Collection" with a blank address, so check the address first.
        answered = clean(html.unescape(place.group(1))) if place else None
        if not answered:
            raise SourceError(6, f"{name} did not confirm the address in its collection answer", url=cfg["url"], publisher=name)
        if not same_answer(record, row["_place"], answered):
            raise UnconfirmedAddress(f"the council's collection answer was for {answered}")
        parts = re.findall(r"(?s)<th(?:\s[^>]*)?>(.*?)</th>.*?<td(?:\s[^>]*)?>(.*?)</td>", page)
        if not parts:
            raise SourceError(6, f"{name} collection page layout has changed", url=cfg["url"], publisher=name)
        found.extend(collection(clean(html.unescape(what)) or "Collection", html.unescape(day), council_address=answered) for what, day in parts)
    return found


def layer_fields(cfg: dict[str, Any]) -> list[str]:
    fields = [*cfg.get("days", {}), *cfg["details"], *cfg.get("dated_text", []), *cfg.get("this_week", {}).values()]
    fields += [cfg[key] for key in ("day", "week_group", "what", "council_address", "road", "source_note") if key in cfg]
    return list(dict.fromkeys(fields))


def own_records(record: dict[str, Any], rows: list[dict[str, Any]], field: str, day: str) -> list[dict[str, Any]]:
    """The land at a point can carry its neighbours' records too. Keep this address's; refuse if there are only others."""
    named = [r for r in rows if clean(r[field])]
    ours = [r for r in named if names_this_address(record, r[field])]
    if named and not ours:
        listed = sorted({str(clean(r[field])) for r in named})
        more = f" and {len(listed) - 6} more" if len(listed) > 6 else ""
        raise UnconfirmedAddress(f"the council's records for this land are for {'; '.join(listed[:6])}{more}")
    if not named and any(clean(r[day]) for r in rows):
        raise UnconfirmedAddress("the council's record for this land gives no address")
    exact = [r for r in ours if record["number"].lower() in council_numbers(record, r[field])]
    return exact or ours or rows


def from_layer(record: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> list[dict[str, Any]]:
    area = cfg["kind"] == "area"
    params: dict[str, Any] = {
        "geometry": f"{record['lon']},{record['lat']}", "geometryType": "esriGeometryPoint",
        "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
    }
    if not area:
        params.update(distance=ROAD_SEARCH_METRES, units="esriSRUnit_Meter")
    rows = [f["attributes"] for f in arcgis_query(cfg["url"], name, layer_fields(cfg), **params)]
    if not area:
        rows = [r for r in rows if tokens(r[cfg["road"]]) == tokens(record["road"])]
        # The map draws stretches of road, not addresses, so nothing says which stretch serves this one.
        if len({tuple(weekdays_in(r[cfg["day"]])) for r in rows}) > 1:
            listed = "; ".join(sorted({str(clean(r[cfg["day"]]) or "no day") for r in rows}))
            raise UnconfirmedAddress(f"the council's map gives different days for stretches of this road within {ROAD_SEARCH_METRES} metres ({listed}) and does not show which one serves this address")
    if "council_address" in cfg:
        rows = own_records(record, rows, cfg["council_address"], cfg["day"])
    found: list[dict[str, Any]] = []
    for row in rows:
        details = {label: clean(row[field]) for field, label in cfg["details"].items() if clean(row[field])}
        address = row.get(cfg.get("council_address", ""))
        days = cfg.get("days") or {cfg["day"]: clean(row.get(cfg.get("what", ""))) or "Kerbside collection"}
        for field, what in days.items():
            item = collection(what, row[field], details=dict(details), council_address=address)
            if "dated_text" in cfg:
                item["_dates"] = dated_text(row, cfg, name)
            if "this_week" in cfg and what != "Rubbish bag":
                item["this_week"] = this_week(row, cfg, name, today)
                if fold(row[field]).strip() == "none":
                    # A day of "None" is the standing answer, in the route's words, unless the same record's week text lists a
                    # collection. However old that text is, the record then contradicts itself and answers nothing.
                    item["regular_day"] = None
                    route, said = details.get(cfg["standing_text"]) or "None", clean(row[cfg["this_week"]["text"]])
                    if said and not fold(said).startswith("no "):
                        item["dates_note"] = (
                            f"No answer given: the council's map contradicts itself here. It lists no recycling day (\"{route}\"), but its text "
                            f"for the week starting {item['this_week']['week_starting']} says \"{said}\". Check with the council."
                        )
                    else:
                        item.update(available=False, council_text=route)
            if "week_group" in cfg and re.search(r"[1-9]", str(row[cfg["week_group"]] or "")):
                item["_week_group"] = True
            if cfg.get("source_note") and clean(row[cfg["source_note"]]):
                item["council_note"] = clean(row[cfg["source_note"]])
            if item not in found:
                found.append(item)
    return found


def dated_text(row: dict[str, Any], cfg: dict[str, Any], name: str) -> list[tuple[date, str | None]] | None:
    """Rotorua publishes text such as "Wednesday 23/12/2026 Rubbish and FOGO"."""
    dates = []
    for field in cfg["dated_text"]:
        text = clean(row[field])
        match = re.fullmatch(r"[A-Z][a-z]+day (\d{1,2})/(\d{1,2})/(\d{4}) (.+)", text or "")
        if match:
            dates.append((iso_day(f"{match.group(3)}-{int(match.group(2)):02}-{int(match.group(1)):02}", (cfg["url"], name)), match.group(4)))
        elif text and weekdays_in(row[cfg["day"]]):
            raise SourceError(6, f"{name} changed how it writes collection dates", url=cfg["url"], publisher=name)
    if not dates and weekdays_in(row[cfg["day"]]):
        raise SourceError(6, f"{name} lists a collection day but no dates", url=cfg["url"], publisher=name)
    return dates or None


def this_week(row: dict[str, Any], cfg: dict[str, Any], name: str, today: date) -> dict[str, Any]:
    try:
        start = datetime.fromtimestamp(row[cfg["this_week"]["date"]] / 1000, timezone.utc).date()
    except (TypeError, ValueError, OverflowError):
        raise SourceError(6, f"{name} is missing the date its week text applies to", url=cfg["url"], publisher=name) from None
    text = clean(row[cfg["this_week"]["text"]])
    # The text can cover the week after its own, so it still counts then. It can also be put up a few days early.
    status = {-1: "next_week", 0: "current", 1: "last_week"}.get((today - start).days // 7, "out_of_date")
    if status == "last_week" and not re.search(r"(?i)\b(next|every) week\b", text or ""):
        status = "out_of_date"
    return {"week_starting": start.isoformat(), "status": status, "council_text": None if status == "out_of_date" else text}


def said_for_week(week: dict[str, Any], day: date) -> str | None:
    """What the council's text says goes out in the week of this date. None when it does not cover that week.

    The text is written for one week: "Bin this week / Crate Next week", "Bin and Crate every week", "No Recycle collection".
    """
    text = week["council_text"] or ""
    ahead = (day - date.fromisoformat(week["week_starting"])).days // 7
    if ahead < 0 or fold(text).startswith("no "):
        return None
    for part in text.split("/"):
        match = re.fullmatch(r"(?i)\s*(.+?)\s+(this|next|every) week\s*", part)
        if match and match.group(2).lower() in ("every", {0: "this", 1: "next"}.get(ahead)):
            return match.group(1)
    return None


def layer_edit_date(cfg: dict[str, Any], name: str) -> str | None:
    info = request(cfg["url"] + "?f=json", name)
    if not isinstance(info, dict) or info.get("error"):
        raise SourceError(6, f"the {name} map layer has changed or been removed", url=cfg["url"], publisher=name)
    edited = info.get("editingInfo") or {}
    stamp = edited.get("dataLastEditDate") or edited.get("lastEditDate")
    return datetime.fromtimestamp(stamp / 1000, NZ_TZ).date().isoformat() if stamp else None


SOURCES: dict[str, Callable[..., list[dict[str, Any]]]] = {
    "hamilton": from_hamilton, "waikato": from_waikato, "wbop": from_wbop, "hawkes_bay": from_hawkes_bay,
    "area": from_layer, "road": from_layer,
}


# --- holidays --------------------------------------------------------------


def page_text(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", page)
    return re.sub(r"[\s​]+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))).strip()


def notice_is_current(text: str, today: date) -> bool | None:
    """Check weekday/date pairs against the calendar. None when the text has no dates."""
    pairs = re.findall(r"(?i)\b(mon|tues|wednes|thurs|fri|satur|sun)day (\d{1,2}) (%s)[a-z]*(?:,? (\d{4}))?" % "|".join(MONTHS), text)
    if not pairs:
        return None
    for name, day, month, year in pairs:
        options = []
        for candidate in [int(year)] if year else [today.year - 1, today.year, today.year + 1]:
            try:
                options.append(date(candidate, MONTHS.index(month.lower()) + 1, int(day)))
            except ValueError:
                return False
        nearest = min(options, key=lambda d: abs((d - today).days)) if options else None
        if nearest is None or abs((nearest - today).days) > 90 or not DAYS[nearest.weekday()].lower().startswith(name.lower()):
            return False
    return True


def holiday_check(cfg: dict[str, Any], name: str, today: date, has_note: bool) -> dict[str, Any]:
    near = holidays_between(today - timedelta(days=7), today + timedelta(days=14))
    result: dict[str, Any] = {"public_holidays_near": [{"date": d.isoformat(), "name": n} for d, n in near.items()]}
    if not near:
        return {**result, "status": "no_national_holiday_near", "message": "No national public holiday from 7 days ago to 14 days ahead. Regional anniversary days were not checked."}
    if "notice" not in cfg:
        if has_note:
            return {**result, "status": "council_note", "message": "The council's data includes its own holiday note; see council_note and the data date."}
        return {**result, "status": "not_checked", "message": f"Holiday changes were not checked: this source does not state them. Check {cfg['page']}"}
    url, start, end = cfg["notice"]
    result["notice_url"] = url
    try:
        text = page_text(request(url, name, as_json=False))
    except SourceError as exc:
        return {**result, "status": "not_checked", "message": f"Holiday changes were not checked: {exc}. Check {url}"}
    begin = re.search(start, text)
    finish = re.compile(end).search(text, begin.end()) if begin else None
    if not begin or not finish or finish.start() - begin.start() > 3000:
        return {**result, "status": "not_checked", "message": f"Holiday changes were not checked: the council's notice was not found where expected. Check {url}"}
    notice = text[begin.start(): finish.start()].strip()
    current = notice_is_current(notice, today)
    if current is False:
        return {**result, "status": "not_checked", "message": f"Holiday changes were not checked: the council's notice looks like another year's. Check {url}"}
    message = "The council's own holiday notice is quoted. It overrides the dates in this result."
    if current is None:
        message += " The notice gives no dates, so it may be a standing rule."
    return {**result, "status": "council_notice", "notice": notice, "message": message}


def finish_dates(items: list[dict[str, Any]], today: date) -> bool:
    """Turn internal dates into labelled output. Returns True when a published date is already past."""
    names = holidays_between(today - timedelta(days=60), today + timedelta(days=60))
    past = False
    for item in items:
        published, regular = item.pop("_dates"), weekdays_in(item["regular_day"])
        in_week_group = item.pop("_week_group", False)
        entries = []
        if published:
            for day, text in published:
                entry = {"date": day.isoformat(), "weekday": DAYS[day.weekday()], "basis": "published_by_council"}
                if text:
                    entry["council_text"] = text
                if regular and day.weekday() not in regular:
                    entry["differs_from_regular_day"] = True
                if day < today:
                    entry["already_past"] = past = True
                entries.append((day, entry))
        elif regular and (often := str(item.get("details", {}).get("frequency") or "weekly")).lower() != "weekly":
            # The weekday comes round every week, but this bin does not. A date would be wrong every other time.
            item["dates_note"] = f"No date given: the council says {often.lower()} and does not say which weeks. Check with the council."
        elif regular and in_week_group:
            item["dates_note"] = "No date given: the council puts this address in a week group and does not say which weeks that is, or which bins go out. Check with the council."
        else:
            for weekday in regular:
                day = today + timedelta(days=(weekday - today.weekday()) % 7)
                entry = {"date": day.isoformat(), "weekday": DAYS[weekday], "basis": "next_regular_weekday"}
                if "this_week" in item:
                    goes_out = said_for_week(item["this_week"], day)
                    if not goes_out:
                        week = item["this_week"]
                        text = f'says "{week["council_text"]}"' if week["council_text"] else "is out of date"
                        item["dates_note"] = f"No date given: the council's text for the week starting {week['week_starting']} {text}, and nothing says what happens on {DAYS[weekday]} {day.isoformat()}. Check with the council."
                        continue
                    entry["council_text"] = goes_out
                entries.append((day, entry))
        for day, entry in entries:
            if day in names:
                entry["public_holiday"] = names[day]
            monday = day - timedelta(days=day.weekday())
            if any(monday <= holiday <= monday + timedelta(days=6) for holiday in names):
                entry["holiday_week"] = True
        item["dates"] = [entry for _, entry in sorted(entries, key=lambda pair: pair[0])]
    return past


# --- commands --------------------------------------------------------------


def linz_meta(retrieved_at: str) -> dict[str, str]:
    return provenance(LINZ_LAYER, LINZ_PUBLISHER, licence=LINZ_LICENCE, retrieved_at=retrieved_at)


def no_match_message() -> str:
    return "no current LINZ address has that street number and road; check the spelling, or try the road without its suburb"


def cmd_lookup(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    kind, found, reading = find_addresses(" ".join(args.address))
    if not found:
        raise InputError(no_match_message())
    status = "near_match" if kind == "near" else "match" if len(found) == 1 else "ambiguous_address"
    note = f"{postcode_note(' '.join(args.address))} {reading}".strip()
    return [{"status": status, **public_address(r), **({"message": note} if note else {})} for r in found], linz_meta(utc_now())


def cmd_next(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    if bool(args.address) == (args.address_id is not None):
        raise InputError("give either an address or --address-id")
    today = nz_today()
    unchecked = postcode_note(" ".join(args.address or []))
    if args.address_id is not None:
        found, kind = [address_by_id(args.address_id)], "exact"
    else:
        kind, found, reading = find_addresses(" ".join(args.address))
        unchecked = f"{unchecked} {reading}".strip()
    linz = linz_meta(utc_now())
    if not found:
        raise InputError(no_match_message())
    if kind == "near" or len(found) > 1:
        status = "near_match" if kind == "near" else "ambiguous_address"
        why = "no address matches everything you gave; these share the number and road" if kind == "near" else "several addresses match"
        message = f"Not looked up: {why}. Choose the right one and run next --address-id with its address_id. {unchecked}".strip()
        return [{"status": status, **public_address(r), "message": message} for r in found], linz
    record = found[0]
    not_current = lifecycle_note(record)
    if unchecked and not_current:
        unchecked = f"{unchecked} {not_current}"
    unchecked = unchecked or not_current
    base = {"address": record["address"], "address_id": record["address_id"], "council": record["council"]}
    key = council_key(record)
    if record["council"] in OTHER_SKILLS:
        skill = OTHER_SKILLS[record["council"]]
        return [{"status": "other_skill", **base, "skill": skill, "message": f"Use the {skill} skill for this council. {unchecked}".strip()}], linz
    if key not in COUNCILS:
        return [{"status": "not_covered", **base, "message": ("This skill has no source for this council. That does not mean there is no collection. " + unchecked).strip()}], linz
    cfg = COUNCILS[key]
    name = f"{key} Council"
    try:
        items = SOURCES[cfg["kind"]](record, cfg, name, today)
    except UnconfirmedAddress as exc:
        advice = "Check" if cfg["kind"] == "road" else "If that is the same property, or you are unsure, check"
        message = f"No day given: {exc}. {advice} with the council: {cfg['page']} {unchecked}".strip()
        return [{"status": "address_not_confirmed", **base, "message": message}], linz
    retrieved = utc_now()
    warnings = [*([record["note"]] if "note" in record else []), *cfg.get("notes", [])]
    if unchecked:
        warnings.append(f"{unchecked} The address used is {record['address']}.")
    data_date = None
    if cfg["kind"] in ("area", "road"):
        data_date = layer_edit_date(cfg, name)
        if data_date and (today - date.fromisoformat(data_date)).days > STALE_LAYER_DAYS:
            warnings.append(f"The council last edited this map data on {data_date}; confirm the day with the council.")
        elif not data_date:
            warnings.append("The council does not publish a date for this map data.")
    else:
        warnings.append("The council does not publish a date for this service's data.")
    past = finish_dates(items, today)
    if not any(c["regular_day"] or c["dates"] for c in items):
        status = "no_collection_listed"
        message = "The council's source lists no collection at this address. The address may be outside its service or missing from its data."
        if items and all(c.get("available") is False for c in items):
            message = "The council says it does not collect from this address. Its own words are in council_text."
    elif past:
        status, message = "out_of_date", "The council's source gave a date that has already passed, so its schedule looks out of date."
    else:
        status, message = "ok", None
    if len({c.get("council_address") for c in items if c.get("council_address")}) > 1:
        warnings.append("The council holds more than one property record here; all are listed.")
    elif cfg["kind"] == "area" and "council_address" not in cfg and len(items) > len(cfg.get("days") or [1]):
        warnings.append("The council's map has overlapping collection areas here; all are listed.")
        days_by_bin: dict[str, set[tuple[int, ...]]] = {}
        for c in items:
            days_by_bin.setdefault(c["what"], set()).add(tuple(weekdays_in(c["regular_day"])))
        if any(len(days) > 1 for days in days_by_bin.values()):
            warnings.append("Those areas give different days for the same bin, and the map does not show which applies to this address. Confirm the day with the council.")
    elif cfg["kind"] == "road" and len(items) > 1:
        warnings.append("The council's map has more than one record for this road here, on the same weekday; all are listed.")
    check = holiday_check(cfg, name, today, any("council_note" in c for c in items))
    if status == "ok" and check["status"] == "not_checked":
        status, message = "holiday_not_checked", "These are the usual days. A public holiday is near and this skill could not check whether it moves them."
    elif status == "ok" and check["status"] == "council_notice":
        message = "Read the council's holiday notice before using a date marked holiday_week."
    result = {"status": status, **base, "as_at": today.isoformat(), "time_zone": "Pacific/Auckland", "collections": items, "holiday_check": check, "council_page": cfg["page"], "data_date": data_date, "warnings": warnings}
    if message:
        result["message"] = message
    meta = provenance(cfg["url"], name, licence=cfg.get("licence"), latest_data=data_date, retrieved_at=retrieved)
    result["address_source"] = {"source_url": LINZ_LAYER, "publisher": LINZ_PUBLISHER, "licence": LINZ_LICENCE}
    return [result], meta


def cmd_councils(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, str]]:
    kinds = {"hamilton": "dates", "waikato": "dates", "wbop": "dates", "hawkes_bay": "weekday"}
    rows = []
    for name, cfg in COUNCILS.items():
        gives = "dates" if "dated_text" in cfg else "weekday and this week's bins" if "this_week" in cfg else kinds.get(cfg["kind"], "weekday")
        rows.append({"council": name, "coverage": "covered", "gives": gives, "holiday_notice": "notice" in cfg, "source_url": cfg["url"], "council_page": cfg["page"]})
    rows += [{"council": name, "coverage": "other_skill", "skill": skill} for name, skill in OTHER_SKILLS.items()]
    meta = linz_meta(utc_now())
    return sorted(rows, key=lambda r: r["council"]), meta


def print_human(command: str, results: list[dict[str, Any]], meta: dict[str, str]) -> None:
    said = None
    for r in results:
        if command == "councils":
            print(f"{r['council']}: {r.get('gives') or 'use ' + r['skill']}")
            continue
        print(f"{r['address']} ({r['council'] or 'council unknown'}) [{r['status']}] address_id {r['address_id']}")
        if r.get("message") and r["message"] != said:
            said = r["message"]
            print(f"  {said}")
        for c in r.get("collections", []):
            extra = f" [{c['council_address']}]" if c.get("council_address") else ""
            print(f"  {c['what']}: {c['regular_day'] or c.get('council_text') or 'no day given'}{extra}")
            for d in c["dates"]:
                bits = ["council date" if d["basis"] == "published_by_council" else "next usual day"]
                bits += [d[k] for k in ("council_text", "public_holiday") if d.get(k)]
                bits += [label for k, label in (("differs_from_regular_day", "not the usual day"), ("already_past", "already past")) if d.get(k)]
                print(f"    {d['weekday']} {d['date']} ({'; '.join(bits)})")
            if c.get("dates_note"):
                print(f"    {c['dates_note']}")
            if c.get("this_week"):
                week = c["this_week"]
                when = {"last_week": " (last week)", "next_week": " (next week)"}.get(week["status"], "")
                print(f"    Council text for the week starting {week['week_starting']}{when}: {week['council_text'] or 'council text is out of date'}")
            for label, value in c.get("details", {}).items():
                print(f"    {label}: {value}")
            if c.get("council_note"):
                print(f"    Council note: {c['council_note']}")
        if r.get("holiday_check"):
            check = r["holiday_check"]
            print(f"  Holidays: {check['message']}")
            if check.get("notice"):
                print(f"    \"{check['notice']}\"\n    {check['notice_url']}")
        for warning in r.get("warnings", []):
            print(f"  Note: {warning}")
        if r.get("council_page"):
            print(f"  Council page: {r['council_page']}")
    if meta.get("latest_data"):
        print(f"Data last edited: {meta['latest_data']}")
    print(f"Source: {meta['publisher']} {meta['source_url']} (retrieved {meta['retrieved_at']})")


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Council kerbside collection days for a New Zealand address")
    sub = parser.add_subparsers(dest="command", required=True)
    lookup = sub.add_parser("lookup", help="list every LINZ address that matches")
    lookup.add_argument("address", nargs="+", help="street address, e.g. 9 Richmond Avenue, Taupō")
    nxt = sub.add_parser("next", help="show collection days for one address")
    nxt.add_argument("address", nargs="*", help="street address, e.g. 9 Richmond Avenue, Taupō")
    nxt.add_argument("--address-id", type=int, help="LINZ address_id from lookup")
    councils = sub.add_parser("councils", help="list covered councils")
    for command in (lookup, nxt, councils):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    meta, retry = linz_meta(utc_now()), None
    try:
        args = build_parser().parse_args(argv)
        results, meta = {"lookup": cmd_lookup, "next": cmd_next, "councils": cmd_councils}[args.command](args)
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            print_human(args.command, results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except SourceError as exc:
        code, message, retry = exc.code, str(exc), exc.retry_after
        meta = provenance(exc.url, exc.publisher)
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry), indent=2, ensure_ascii=False))
    else:
        print(f"{SKILL}: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
