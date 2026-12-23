#!/usr/bin/env python3
"""Open council valuation layers, looked up by a LINZ address point.

Only the columns named in COUNCILS are requested or returned. Owner and ratepayer names, account
balances and free-text legal descriptions are left out on purpose.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import nzfetch

PLACE_CLI = Path(__file__).resolve().parents[2] / "nz-place" / "scripts" / "cli.py"
LAYER_HOSTS = frozenset({"services.arcgis.com", "services1.arcgis.com", "services2.arcgis.com",
                         "gis.ecan.govt.nz", "apps.dunedin.govt.nz"})
TIMEOUT = 30
SHOWN = 50


def number(value: Any) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if float(value).is_integer() else round(float(value), 2)


def text(value: Any) -> str | None:
    return re.sub(r"\s+", " ", str(value)).strip(" ,") or None if value is not None else None


def day(value: Any) -> str | None:
    """Epoch milliseconds to a UTC date."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return datetime.fromtimestamp(value / 1000, timezone.utc).date().isoformat()


def hectares(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(value * 10000) or None


CANTERBURY = ("Ashburton District", "Christchurch City", "Hurunui District", "Kaikoura District", "Mackenzie District",
              "Selwyn District", "Timaru District", "Waimakariri District", "Waimate District", "Waitaki District")
CC_BY = "CC BY 4.0"

# output name -> (source column, converter). `areas` are LINZ council names.
COUNCILS: tuple[dict[str, Any], ...] = (
    {
        "name": "Auckland Council", "areas": ("Auckland",),
        "url": "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/AGOL_RateAccountInfo1_gdb/FeatureServer/0",
        "terms": "The layer's licence field says only 'Public'. No reuse licence is stated.",
        "note": "A 2024 revaluation snapshot last edited in June 2025. It has no rates total: run `rates <property_id>` for that.",
        "fields": {
            "property_id": ("RATESASSESSMENTNUM", text), "council_address": ("FORMATTEDADDRESS", text),
            "valuation_reference": ("VALUATIONREF", text), "capital_value": ("LCV", number), "land_value": ("LLV", number),
            "valuation_date": ("LATESTVALUATIONDATE", day), "previous_capital_value": ("CV", number),
            "previous_land_value": ("LV", number), "previous_valuation_date": ("VALUATIONDATE", day),
            "land_area_text": ("AREALABEL", text),
        },
    },
    {
        "name": "Canterbury councils (published by Environment Canterbury)", "areas": CANTERBURY,
        "url": "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Property_Details/MapServer/2",
        "terms": "No licence on this layer. A related Environment Canterbury item is CC BY 4.0.",
        "note": "No rates totals. record_date shows how old each row is. Kaikōura rows give land value only, and Waitaki is only partly covered.",
        "fields": {
            "council": ("LocalCouncil", text), "council_address": ("StreetAddress", text), "council_locality": ("LocalityName", text),
            "valuation_reference": ("ValuationNo", text), "capital_value": ("CapitalValue", number),
            "land_value": ("LandValue", number), "improvements_value": ("ImprovementsValue", number),
            "land_area_m2": ("RatingHectares", hectares), "record_date": ("PublishDate", day),
        },
    },
    {
        "name": "New Plymouth District Council", "areas": ("New Plymouth District",),
        "url": "https://services2.arcgis.com/JthOmqz8HxPqljUO/arcgis/rest/services/OpenData_Cadastral/FeatureServer/0",
        "terms": CC_BY, "dash_is_unit": True, "note": "annual_rates is the council's figure for rates_year.",
        "fields": {
            "council_address": ("full_address", text), "valuation_reference": ("AS_ASSESS_NO", text),
            "capital_value": ("capital_value", number), "land_value": ("land_value", number),
            "annual_rates": ("annual_rates", number), "rates_year": ("rate_year", number),
            "land_area_m2": ("property_area", hectares),
        },
    },
    {
        "name": "Stratford and South Taranaki District Councils (published by Taranaki Regional Council)",
        "areas": ("Stratford District", "South Taranaki District"),
        "url": "https://services.arcgis.com/MMPHUPU6MnEt0lEK/arcgis/rest/services/Property_Rating/FeatureServer/0",
        "terms": CC_BY,
        "note": "source_valuation_date is 01/07/2026 on every row, so don't read it as the revaluation date. Some rows have no values.",
        "fields": {
            "council_address": ("Property_Address", text), "valuation_reference": ("Assessment", text),
            "capital_value": ("Capital_Value", number), "land_value": ("Land_Value", number),
            "annual_rates": ("Total_Rates", number), "district_rates": ("District_Rates", number),
            "regional_rates": ("Regional_Rates", number), "source_valuation_date": ("Valuation_Date", text),
            "land_area_m2": ("Land_Area", hectares),
        },
    },
    {
        "name": "Dunedin City Council", "areas": ("Dunedin City",),
        "url": "https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Rates/FeatureServer/0",
        "terms": "No reuse licence is stated.", "dash_is_unit": True,  # "2 - 1 Green Street" is flat 2 at number 1
        "note": "One rating valuation only: the source doesn't say whether it is a capital value. The layer's own description calls it 'Proto'.",
        "fields": {
            "council_address": ("Formatted_address", text), "valuation_reference": ("VGNumber", text),
            "rating_valuation": ("Rateable_Value", number), "annual_rates": ("Total_rates", number),
            "rates_year": ("Rateable_Year", text), "land_area_m2": ("Area_Ha", hectares),
            "land_use_description": ("Land_Use_Descript", text),
        },
    },
    {
        "name": "Hutt City Council", "areas": ("Lower Hutt City",),
        "url": "https://services1.arcgis.com/DlsnLEhGfXazS5Er/arcgis/rest/services/Hutt_City_Properties_view/FeatureServer/1",
        "terms": "Published as a public rates register under section 28 of the Local Government (Rating) Act 2002. No reuse licence is stated.",
        "note": "The source doesn't say which years 'current' and 'past' are.",
        "fields": {
            "council_address": ("prop_address", text), "valuation_reference": ("valuation", text), "property_status": ("prop_status", text),
            "capital_value": ("capital_value", number), "land_value": ("land_value", number),
            "annual_rates": ("total_rates", number), "district_rates": ("council_rates", number), "regional_rates": ("regional_rates", number),
            "previous_capital_value": ("past_capital_value", number), "previous_land_value": ("past_land_value", number),
            "previous_annual_rates": ("past_total_rates", number), "land_area_m2": ("prop_area", number),
            "land_use_description": ("rating_category_desc", text),
        },
    },
)
Fail = Callable[[str, int], None]


def find_address(query: str, die: Fail) -> dict[str, Any]:
    """Address lookup lives in nz-place; this runs it rather than copying it."""
    if not PLACE_CLI.is_file():
        die("address lookup needs the nz-place skill installed beside this one", 3)
    try:
        done = subprocess.run([sys.executable, str(PLACE_CLI), "address", "--no-areas", "--json", "--", query],
                              capture_output=True, text=True, timeout=90, check=False)
        data = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        die("network error: address lookup timed out", 5)
    except json.JSONDecodeError:
        die("the nz-place skill gave no readable answer", 6)
    if done.returncode or "error" in data:
        error = data.get("error") or {}
        die(f"address lookup failed: {error.get('message', 'unknown error')}", done.returncode or 6)
    if data.get("match_status") not in ("one_match", "several_matches", "no_match"):
        die("the nz-place skill's answer has changed format", 6)
    return data


def council_for(area: str | None) -> dict[str, Any] | None:
    return next((c for c in COUNCILS if area in c["areas"]), None)


def get_json(url: str, die: Fail) -> dict[str, Any]:
    try:
        data = nzfetch.fetch_json(url, timeout=TIMEOUT, max_bytes=8 * 1024 * 1024, allowed_hosts=LAYER_HOSTS)
    except nzfetch.Blocked as exc:
        die(f"network error: council layer blocked or rate limited: {exc}", 4)
    except nzfetch.UnexpectedReply as exc:
        die(f"council layer has changed: {exc}", 6)
    except nzfetch.FetchError as exc:
        die(f"network error: council layer could not be read: {exc}", 5)
    if not isinstance(data, dict):
        die("council layer returned an unexpected format", 6)
    if data.get("error"):
        error = data["error"] if isinstance(data["error"], dict) else {}
        die(f"council layer refused the query: {error.get('message')} {error.get('details')}", 5 if isinstance(error.get("code"), int) and error["code"] >= 500 else 6)
    return data


# Dashes and quotes that phones and documents swap in for "-" and "'".
PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d", "-"),
                       **dict.fromkeys("\u2018\u2019\u201b\u2032\u02b9\u02bb\u02bc\u02bd\u00b4\uff07`", "'")})


def words(value: str | None) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", (value or "").translate(PLAIN)) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", plain.lower().replace("'", "")))


# "2/13", "2/13-15", "Unit 2 - 13", "Unit 2, 13" or, without a unit word, "2 - 13".
NUMBER = r"(?P<{0}>\d+)\s?(?P<{0}_suffix>[a-z](?![a-z0-9]))?(?![a-z0-9])"
UNIT_WORD = r"(?:unit|flat|apartment|apt)\s+"
UNIT = r"(?P<unit>[a-z]?\d+(?:\s?[a-z](?![a-z0-9]))?|[a-z])"
RANGE = NUMBER.format("low") + r"(?:\s*-\s*" + NUMBER.format("high") + ")?"
SLASH_RE = re.compile(rf"(?:{UNIT_WORD})?(?P<unit>[a-z0-9]+)\s*/\s*{RANGE}", re.IGNORECASE)
WORD_RE = re.compile(rf"{UNIT_WORD}{UNIT}(?:\s*-\s*|[\s,]+){NUMBER.format('low')}", re.IGNORECASE)
DASH_RE = re.compile(rf"{UNIT}\s+-\s+{NUMBER.format('low')}", re.IGNORECASE)
RANGE_RE = re.compile(RANGE, re.IGNORECASE)
End = tuple[int, str]


# One spelling for each kind of road, so "Rd" is "Road" but "Miranda Road" is not "Miranda Street".
SHORT = {
    "alley": "aly", "avenue": "ave", "av": "ave", "boulevard": "blvd", "circle": "cir", "close": "cl", "court": "ct", "crescent": "cres",
    "cr": "cres", "drive": "dr", "drv": "dr", "esplanade": "esp", "gardens": "gdns", "grove": "gr", "grv": "gr", "heights": "hts", "highway": "hwy",
    "lane": "ln", "mount": "mt", "parade": "pde", "place": "pl", "quay": "qy", "road": "rd", "saint": "st", "square": "sq", "street": "st",
    "str": "st", "terrace": "tce", "ter": "tce", "terr": "tce", "track": "trk", "walk": "wlk",
    "north": "n", "nth": "n", "south": "s", "sth": "s", "east": "e", "west": "w", "upper": "upr", "lower": "lwr", "extension": "extn", "ext": "extn",
}
ROAD_TYPES = {"aly", "ave", "blvd", "cir", "cl", "ct", "cres", "dr", "esp", "gdns", "gr", "hts", "hwy", "ln", "pde", "pl", "qy", "rd", "sq", "st",
              "tce", "trk", "wlk", "way", "rise", "mews", "row", "view", "bank", "beach", "pass", "steps", "mile", "cove", "line", "parkway", "bay"}
ROAD_ENDS = {"n", "s", "e", "w", "upr", "lwr", "extn", "central"}


def road_words(value: str | None) -> list[str]:
    text = re.sub(r"\b(?:sh|state (?:highway|hwy)) ?(?=\d)", "sh ", words(value))
    return [SHORT.get(word, word) for word in text.split()]


def compare_road(address: dict[str, Any], council_address: str) -> str:
    """Is the council's address on this road? The whole name counts: Main Road South is not Main Road."""
    base, full = road_words(address.get("road_name")), road_words(address.get("full_road_name"))
    if not full or full[:len(base)] != base:  # "Te Ara Karoiroa" is filed under "Karoiroa"
        base = full or base
    kind = full[len(base):]
    shown = road_words(council_address)
    # The road starts at the first word that isn't part of the number: "Unit 2 - 13", "51 L - 71", "1/349 & 329".
    start = next((n for n, word in enumerate(shown) if not (word.isdigit() or re.fullmatch(r"[a-z]?\d+[a-z]?|unit|flat|apartment|apt", word)
                                                          or (len(word) == 1 and shown[n:n + len(base)] != base))), len(shown))
    if not base or shown[start:start + len(base)] != base:
        return "different"
    after = shown[start + len(base):]
    places = [road_words(part) for field in ("suburb_locality", "town_city", "territorial_authority")
              for part in (address.get(field) or "").split("/") if part]
    if after[:len(kind)] == kind:
        after = after[len(kind):]
        # "Main Road South Dunedin" can be Main Road in South Dunedin; "Main Road South" cannot be told from another road.
        another = bool(after) and after[0] in ROAD_ENDS | (set() if kind else ROAD_TYPES)
        return "unknown" if another and not any(after[:len(place)] == place for place in places) else "same"
    return "different" if kind and after and after[0] in ROAD_TYPES and after[0] != kind[0] else "unknown"


def high_suffix(address: dict[str, Any]) -> str:
    """LINZ gives the letter on the upper end of a range ("1A-7A") only in the full address."""
    found = re.search(rf"-\s*{address.get('address_number_high')}([A-Za-z])\b", address.get("full_address") or "")
    return found[1].upper() if found else ""


def covers(shown: re.Match | None, unit: str, first: End, last: End) -> bool:
    """Does this reading of the council's address take in the whole address asked for?"""
    if not shown:
        return False
    parts = shown.groupdict()
    if re.sub(r"\s", "", parts.get("unit") or "").upper() != unit:
        return False
    low = (int(parts["low"]), (parts["low_suffix"] or "").upper())
    high = (int(parts["high"]), (parts["high_suffix"] or "").upper()) if parts.get("high") else low
    # A range has to be covered from end to end: the value of 63 alone is not the value of 63-65.
    if not low <= first <= last <= high:
        return False
    # A lettered number inside a range of plain ones, or the reverse, may be a different property.
    return low[0] == high[0] or all(end in (low, high) or not (end[1] or low[1]) for end in (first, last))


def compare_address(address: dict[str, Any], council_address: str | None, dash_is_unit: bool = False) -> str:
    """Does the council's address for this land agree with the one asked for? 'same', 'different' or 'unknown'."""
    number = compare_number(address, council_address, dash_is_unit)
    if number is None:
        return "unknown"
    checks = {number, compare_road(address, council_address or "")}
    return "different" if "different" in checks else "unknown" if "unknown" in checks else "same"


def compare_number(address: dict[str, Any], council_address: str | None, dash_is_unit: bool) -> str | None:
    """The same for the number alone, or None when either side has no number."""
    shown = (council_address or "").translate(PLAIN).strip()
    slash, word, dash, plain = (pattern.match(shown) for pattern in (SLASH_RE, WORD_RE, DASH_RE, RANGE_RE))
    if not (slash or word or dash or plain) or not address.get("address_number"):
        return None
    first = (address["address_number"], (address.get("address_number_suffix") or "").upper())
    last = (address["address_number_high"], high_suffix(address)) if address.get("address_number_high") else first
    asked = (re.sub(r"\s", "", address.get("unit") or "").upper(), first, last)
    if slash or word or not dash or dash_is_unit:
        return "same" if covers(slash or word or dash or plain, *asked) else "different"
    # "12 - 16 Union Street" can be flat 12 at number 16, or numbers 12 to 16: some councils write both that way.
    if covers(dash, *asked):
        return "same"
    if not covers(plain, *asked):
        return "different"
    return "same" if last != first else "unknown"


def valuations(address: dict[str, Any], council: dict[str, Any], die: Fail) -> dict[str, Any]:
    """Every rating unit whose boundary contains the address point."""
    columns = {source for source, _ in council["fields"].values()}
    data = get_json(council["url"] + "/query?" + urllib.parse.urlencode({
        "f": "json", "geometry": f"{address['lon']},{address['lat']}", "geometryType": "esriGeometryPoint", "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(sorted(columns)), "returnGeometry": "false",
    }), die)
    if not isinstance(data.get("features"), list):
        die("council layer format changed: no feature list", 6)
    records = []
    for feature in data["features"]:
        row = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(row, dict) or columns - set(row):
            die("council layer format changed: expected columns are missing", 6)
        record = {name: convert(row[source]) for name, (source, convert) in council["fields"].items()}
        # Sources use 0 both for "none" and "not loaded", so a zero is reported as unknown and named.
        zeros = [k for k, v in record.items() if v == 0 and k.endswith(("_value", "_rates", "_valuation"))]
        record.update({k: None for k in zeros})
        record["zero_in_source"] = zeros
        record["address_check"] = compare_address(address, record["council_address"], council.get("dash_is_unit", False))
        if record not in records:
            records.append(record)
    records.sort(key=lambda r: (r["address_check"] != "same", r["council_address"] or "", r["valuation_reference"] or ""))
    metadata = get_json(council["url"] + "?f=json", die)
    edited = day((metadata.get("editingInfo") or {}).get("dataLastEditDate"))
    return {"records": records, "complete": not data.get("exceededTransferLimit"), "data_edited": edited}


def lookup(query: str, die: Fail) -> dict[str, Any]:
    found = find_address(query, die)
    base: dict[str, Any] = {"kind": "valuations", "query": query, "lookup_status": found["match_status"], "results": [], "notes": [],
                            "address_source": found["meta"]}
    if found["match_status"] == "several_matches":
        return {**base, "lookup_status": "several_addresses", "candidates": found["results"], "total_candidates": found["total_matches"],
                "notes": [*found["notes"], "Ask which address is meant; don't choose one for the user."]}
    if found["match_status"] == "no_match":
        return {**base, "lookup_status": "address_not_found", "candidates": found["similar"], "total_candidates": found["total_similar"],
                "notes": [*found["notes"], "This does not prove the address doesn't exist. LINZ suburb names can differ from everyday ones."]}
    address = found["results"][0]
    if address.get("match", "exact") != "exact":
        return {**base, "lookup_status": "only_part_of_number", "candidates": found["results"], "total_candidates": found["total_matches"],
                "notes": [*found["notes"], "LINZ has no address with exactly this number, only a unit, letter or range at it. Its value may not be the whole "
                          "property's, so none was looked up. Confirm which one is meant, then run again with the full address."]}
    area = address["territorial_authority"]
    council = council_for(area)
    if not council:
        covered = ", ".join(sorted(a for c in COUNCILS for a in c["areas"]))
        die(f"no open valuation layer for {area or 'this council'}. Covered: {covered}. Try that council's own rates search.", 7)
    result = valuations(address, council, die)
    records, notes = result["records"], list(found["notes"]) + [council["note"]]
    # Only rows that carry a value count: a blank row says nothing about whose value the others hold.
    checks = {r["address_check"] for r in records if any(r[k] is not None for k in r if k.endswith(("_value", "_valuation")))}
    status = "found" if checks \
        else "found_without_values" if records else "no_rating_unit"
    if checks == {"different"}:
        status = "different_address"
        notes.insert(0, "NOT THIS ADDRESS: the land here is listed by the council only under another address, or under part of this one. Don't give its value as this address's value.")
    elif checks and "same" not in checks:
        status = "unconfirmed_address"
        notes.insert(0, "ADDRESS NOT CONFIRMED: the council's own address for this land is missing or can be read two ways. Confirm it before giving any value as this address's value.")
    if not records:
        notes.append("The council layer has no rating unit at this address point. That means not found here, not a value of zero.")
    if status == "found_without_values":
        notes.append("The council layer holds no valuation for this rating unit. The value is unknown, not zero.")
    if len(records) > 1:
        notes.append(f"{len(records)} rating units cover this point. Up to {SHOWN} are listed; none was chosen.")
    if any(r["address_check"] != "same" for r in records):
        notes.append("address_check shows where the council's own address differs from the one asked for. Confirm before using that value.")
    if any(r["zero_in_source"] for r in records):
        notes.append("The source shows 0 for the fields in zero_in_source. That can mean exempt or not loaded, so they are left as unknown.")
    if not result["complete"]:
        notes.append("The council layer cut this list off, so it is partial.")
    return {**base, "lookup_status": status, "address": address, "council": council["name"],
            "results": records[:SHOWN], "total_rating_units": len(records), "truncated": len(records) > SHOWN or not result["complete"],
            "source_url": council["url"], "terms": council["terms"], "data_edited": result["data_edited"],
            "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"), "notes": notes}


def render(data: dict[str, Any]) -> None:
    if data["lookup_status"] in ("several_addresses", "address_not_found", "only_part_of_number"):
        several = data["lookup_status"] == "several_addresses"
        print(f"{data['total_candidates']} addresses match; none chosen. Run again with the full one:" if several
              else "That exact number is not a LINZ address; not looked up. At this number:" if data["lookup_status"] == "only_part_of_number"
              else "No LINZ address matches." + (" Similar addresses:" if data["candidates"] else ""))
        for row in data["candidates"]:
            print(f"- {row['full_address']} ({row['territorial_authority']})")
    else:
        print(f"{data['address']['full_address']}: {data['total_rating_units']} rating unit(s), {data['council']}")
        for row in data["results"]:
            print(f"- {row['council_address'] or 'no council address'} [address check: {row['address_check']}]")
            for key, value in row.items():
                if key in ("council_address", "address_check", "zero_in_source"):
                    continue
                if key in row["zero_in_source"]:
                    shown = "unknown (source shows 0)"
                elif value is None:
                    shown = "not given"
                else:
                    shown = f"${value:,}" if key.endswith(("_value", "_rates", "_valuation")) else value
                print(f"    {key.replace('_', ' ')}: {shown}")
        print(f"Source: {data['source_url']}; data edited {data['data_edited'] or 'not stated'}; retrieved {data['retrieved_at']}")
        print(f"Terms: {data['terms']}")
    for note in data["notes"]:
        print(f"Note: {note}")


def coverage() -> list[dict[str, Any]]:
    return [{"council": c["name"], "areas": list(c["areas"]), "fields": list(c["fields"]), "terms": c["terms"],
             "note": c["note"], "source_url": c["url"]} for c in COUNCILS]
