#!/usr/bin/env python3
"""Council adapters. Parsers are pure functions; only the fetch_* helpers touch the network.

Nothing here decides whether anyone may take water. For Canterbury, Hawke's Bay
and Horizons the status is the council's own. For Wellington and Gisborne only
the published cut-offs and the measured flow are returned.
"""
from __future__ import annotations

import html
import math
import pathlib
import re
import statistics
import sys
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

NZ = ZoneInfo("Pacific/Auckland")
NZST = timezone(timedelta(hours=12))  # Hilltop servers keep standard time all year
TIMEOUT = 40

NOT_RESTRICTED = "not_restricted_at_this_site_and_band"
NEARING = "nearing_restriction_levels"
PARTLY = "partly_restricted"
RESTRICTED = "restricted"
NOT_DECLARED = "not_declared_by_council"
UNKNOWN = "unknown"

HILLTOP_MAX_AGE_HOURS = 6
MAX_FLOW_L_S = 10_000_000  # above any NZ flood
HORIZONS_MAX_FLOW_L_S = 500_000

NOT_CHECKED = (
    "Water shortage directions (Resource Management Act section 329) were not checked.",
    "Irrigation scheme, roster and water-user-group limits were not checked.",
    "Your consent's own conditions were not checked. The consent decides which site and band apply.",
)

COUNCILS = {
    "canterbury": {
        "publisher": "Environment Canterbury",
        "source_url": "https://data.ecan.govt.nz/data/12/Water/Low%20flow%20restrictions/JSON",
        "sites_url": "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer/22/query",
        "contact": {"url": "https://www.ecan.govt.nz/info/contact", "phone": "0800 324 636"},
        "licence": "CC BY 4.0 (data.ecan.govt.nz); that host's robots.txt disallows automated access, so only one site is fetched per request",
        "publishes": "council status: percent of allocation allowed, per band and day",
    },
    "wellington": {
        "publisher": "Greater Wellington Regional Council",
        "source_url": "https://www.gw.govt.nz/your-region/resource-consents/water-takes-and-bores/",
        "hilltop_url": "https://hilltop.gw.govt.nz/data.hts",
        "contact": {"url": "https://www.gw.govt.nz/your-council/contact-us/", "phone": "0800 496 734"},
        "licence": "CC BY 4.0",
        "publishes": "seasonal cut-off flows and live flow; no status feed",
    },
    "horizons": {
        "publisher": "Horizons Regional Council",
        "source_url": "https://www.horizons.govt.nz/environment/water/watermatters/low-flow-restrictions-summary",
        "hilltop_url": "https://hilltopserver.horizons.govt.nz/data.hts",
        "contact": {"url": "https://www.horizons.govt.nz/your-council/about-us/contact-us", "phone": "0508 800 800"},
        "licence": "Personal and business use allowed; republishing a substantial amount needs the council's written consent",
        "publishes": "council status per site by row shading; no trigger flows and no page date",
    },
    "gisborne": {
        "publisher": "Gisborne District Council",
        "source_url": "https://www.gdc.govt.nz/environment/rivers,-water-and-wetlands/our-rivers/water-level-low-flows",
        "hilltop_url": "http://hilltop.gdc.govt.nz/data.hts",
        "contact": {"url": "https://www.gdc.govt.nz/council/contact-us", "phone": "0800 653 800"},
        "licence": None,
        "publishes": "A and B block cut-off flows for two rivers and live flow; the council's own status is not readable",
    },
    "hawkes-bay": {
        "publisher": "Hawke's Bay Regional Council",
        "source_url": "https://data.napier.govt.nz/regional/hbrc/enviro_data/lowflow/table.php",
        "map_url": "https://data.napier.govt.nz/regional/hbrc/enviro_data/lowflow/map.php",
        "contact": {"url": "https://www.hbrc.govt.nz/contact-us/", "phone": "0800 108 838"},
        "licence": "Personal, informational and non-commercial use only; acknowledge the source",
        "publishes": "council status (OK or Ban) for each trigger flow, with the last sample date",
    },
}

NOT_COVERED = {
    "marlborough": "The council publishes 'Class A/B Availability' without defining it, so it is left out until it does.",
    "tasman": "The council server's rationing series stopped on 1 October 2019 still reading 100%, so it is never used.",
    "waikato": "The low-flow status page refuses automated access.",
    "bay-of-plenty": "Only a region-wide water level notice is published, not a status for a site.",
    "southland": "Only a region-wide water level notice is published, not a status for a site.",
    "otago": "Cut-offs are in a plan document; no current status was found.",
    "northland": "No published restriction status was found.",
    "auckland": "No published restriction status was found.",
    "taranaki": "No published restriction status was found.",
    "west-coast": "No published restriction status was found.",
    "nelson": "Restrictions are announced in news posts only.",
}


class SourceChanged(Exception):
    """The source answered, but not in the reviewed format."""


class BadRequest(Exception):
    """The question cannot be answered as asked (unknown or ambiguous name)."""


# --- fetching -------------------------------------------------------------

def _hosts(*urls: str) -> set[str]:
    return {urllib.parse.urlparse(url).hostname or "" for url in urls}


def fetch_text(url: str) -> str:
    return nzfetch.fetch_text(url, timeout=TIMEOUT, accept="text/html,application/xml;q=0.9,*/*;q=0.8", allowed_hosts=_hosts(url))


def fetch_json(url: str):
    return nzfetch.fetch_json(url, timeout=TIMEOUT, allowed_hosts=_hosts(url))


# --- small helpers --------------------------------------------------------

def number(value) -> float | None:
    try:
        result = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def tidy(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def tokens(value: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower().replace("'", "")
    return [t for t in re.split(r"[^a-z0-9]+", plain) if t and t != "at"]


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def resolve_site(query: str, sites: list[dict]) -> tuple[dict, bool]:
    """Return (site, exact). Never guesses between two sites."""
    wanted = tidy(query)
    if not wanted:
        raise BadRequest("--site is empty")
    by_id = [s for s in sites if s.get("id") and s["id"].casefold() == wanted.casefold()]
    if len(by_id) == 1:
        return by_id[0], True
    words = tokens(wanted)
    exact = [s for s in sites if tokens(s["name"]) == words]
    if len(exact) == 1:
        return exact[0], True
    partial = exact or [s for s in sites if words and set(words) <= set(tokens(s["name"]))]
    if len(partial) == 1:
        return partial[0], False
    label = lambda s: f"{s['name']} [{s['id']}]" if s.get("id") else s["name"]  # noqa: E731
    if partial:
        raise BadRequest(f"'{wanted}' matches {len(partial)} sites; name the one on the consent: " + "; ".join(label(s) for s in partial[:12]))
    close = [s for s in sites if set(words) & set(tokens(s["name"])) - {"river", "stream", "creek", "road", "rd", "bridge", "the"}]
    hint = " Similar names: " + "; ".join(label(s) for s in close[:8]) if close else ""
    raise BadRequest(f"no control site named '{wanted}' is published by this council.{hint}")


class _Tables(HTMLParser):
    """Collect tables as rows of cells with their text, classes, links and images."""

    BLOCK = {"p", "br", "div", "li", "td", "th", "tr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[dict]] = []
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.tables.append([])
            self.row = self.cell = None
        elif tag == "tr" and self.tables:
            self.row = {"class": tidy(attrs.get("class")), "cells": []}
            self.tables[-1].append(self.row)
            self.cell = None
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"class": tidy(attrs.get("class")), "text": "", "links": [], "images": []}
            self.row["cells"].append(self.cell)
        elif self.cell is not None:
            if tag == "a" and attrs.get("href"):
                self.cell["links"].append(attrs["href"])
            if tag == "img" and attrs.get("src"):
                self.cell["images"].append(attrs["src"].rsplit("/", 1)[-1])
            if tag in self.BLOCK:
                self.cell["text"] += " "

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.cell = None
        elif tag == "table":
            self.row = self.cell = None
        elif self.cell is not None and tag in self.BLOCK:
            self.cell["text"] += " "

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"] += data


def tables(page: str) -> list[list[dict]]:
    parser = _Tables()
    parser.feed(page)
    for table in parser.tables:
        for row in table:
            for cell in row["cells"]:
                cell["text"] = tidy(cell["text"])
    return parser.tables


def record(council: str, site: dict, now: datetime, **fields) -> dict:
    """One answer for one site and band. Defaults to unknown."""
    base = {
        "council": council,
        "site": site["name"],
        "site_id": site.get("id"),
        "band": None,
        "status": UNKNOWN,
        "status_decided_by": None,
        "unknown_reasons": [],
        "council_published": None,
        "trigger": None,
        "trigger_note": None,
        "reading": None,
        "warnings": [],
        "source_url": COUNCILS[council]["source_url"],
        "council_contact": COUNCILS[council]["contact"],
        "not_checked": list(NOT_CHECKED),
        "checked_at": now.astimezone(NZ).isoformat(timespec="seconds"),
    }
    base.update(fields)
    if base["unknown_reasons"]:
        base["status"], base["status_decided_by"] = UNKNOWN, None
    return base


# --- Hilltop (Wellington, Horizons, Gisborne) -----------------------------

UNITS_TO_L_S = {"m³/sec": 1000.0, "m³/s": 1000.0, "m3/s": 1000.0, "m3/sec": 1000.0, "cumecs": 1000.0, "l/s": 1.0, "l/sec": 1.0}


def parse_hilltop(text: str, site: str) -> list[tuple[datetime, float | None]]:
    """Return [(time in NZST, flow in l/s)], oldest first. [] means the server has no data."""
    try:
        root = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text).strip())
    except ET.ParseError as exc:
        raise SourceChanged(f"flow server reply is not XML: {exc}") from exc
    error = root.findtext("Error")
    if error:
        if "no data" in error.lower():
            return []
        raise SourceChanged(f"flow server error: {tidy(error)[:160]}")
    measurement = root.find("Measurement")
    if measurement is None:
        raise SourceChanged("flow server reply has no Measurement")
    if tidy(measurement.get("SiteName")).casefold() != site.casefold():
        raise SourceChanged("flow server answered for a different site")
    units = tidy(measurement.findtext("DataSource/ItemInfo/Units"))
    if units not in UNITS_TO_L_S:
        raise SourceChanged(f"unreviewed flow unit {units!r}")
    readings = []
    for item in measurement.iterfind("Data/E"):
        value = number(item.findtext("I1"))
        try:
            when = datetime.fromisoformat(item.findtext("T") or "").replace(tzinfo=NZST)
        except ValueError as exc:
            raise SourceChanged("unreadable time in flow server reply") from exc
        # An unreadable value is kept as None, so an older reading is not taken for the newest.
        readings.append((when, None if value is None else value * UNITS_TO_L_S[units]))
    return sorted(readings, key=lambda reading: reading[0])


def fetch_hilltop(council: str, site: str, start: datetime, end: datetime) -> list[tuple[datetime, float | None]]:
    query = urllib.parse.urlencode(
        {
            "Service": "Hilltop", "Request": "GetData", "Site": site, "Measurement": "Flow",
            "From": start.astimezone(NZST).strftime("%Y-%m-%dT%H:%M:%S"),
            "To": end.astimezone(NZST).strftime("%Y-%m-%dT%H:%M:%S"),
        },
        quote_via=urllib.parse.quote,
    )
    return parse_hilltop(fetch_text(f"{COUNCILS[council]['hilltop_url']}?{query}"), site)


def parse_hilltop_sites(text: str) -> dict[str, tuple[float, float]]:
    try:
        root = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text).strip())
    except ET.ParseError as exc:
        raise SourceChanged(f"site list is not XML: {exc}") from exc
    found = {}
    for site in root.iterfind("Site"):
        lat, lon = number(site.findtext("Latitude")), number(site.findtext("Longitude"))
        if lat is not None and lon is not None:
            found[tidy(site.get("Name"))] = (lat, lon)
    if not found:
        raise SourceChanged("the flow server's site list has no coordinates")
    return found


def fetch_hilltop_sites(council: str) -> dict[str, tuple[float, float]]:
    return parse_hilltop_sites(fetch_text(f"{COUNCILS[council]['hilltop_url']}?Service=Hilltop&Request=SiteList&Location=LatLong&Measurement=Flow"))


def judge_flow(readings: list[tuple[datetime, float | None]], now: datetime) -> tuple[dict | None, list[str]]:
    """Describe the newest reading and list every reason not to trust it."""
    usable = [(t, v) for t, v in readings if v is not None]
    if not usable:
        return None, ["The council's flow server sent recent flow values for this site, but none could be read." if readings
                      else "The council's flow server returned no recent flow for this site."]
    when, value = usable[-1]
    age = (now - when).total_seconds() / 3600
    reading = {
        "kind": "flow", "value": round(value, 1), "unit": "l/s",
        "time": when.astimezone(NZ).isoformat(timespec="minutes"), "time_precision": "minute", "age_hours": round(age, 1),
    }
    problems = []
    if readings[-1][0] > when:
        problems.append(f"The flow server's newest value, at {readings[-1][0].astimezone(NZ).isoformat(timespec='minutes')}, could not be read, so the reading before it may be out of date.")
    if age < -0.25:
        problems.append("The newest flow reading is dated in the future.")
    elif age > HILLTOP_MAX_AGE_HOURS:
        problems.append(f"The newest flow reading is {age:.0f} hours old (limit {HILLTOP_MAX_AGE_HOURS}).")
    if value < 0 or value > MAX_FLOW_L_S:
        problems.append(f"The newest flow reading ({value:g} l/s) is not a possible flow.")
    return reading, problems


def previous_day(readings: list[tuple[datetime, float | None]], now: datetime) -> dict:
    """Yesterday's mean and median. The flow servers' day runs midnight to midnight NZST; a reading at the last midnight is today's."""
    end = now.astimezone(NZST).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=1)
    day = [(t, v) for t, v in readings if v is not None and start <= t < end]
    marks = [start] + [t for t, _ in day] + [end]
    gap = max((b - a).total_seconds() / 3600 for a, b in zip(marks, marks[1:]))
    possible = all(0 <= v <= MAX_FLOW_L_S for _, v in day)
    values = [v for _, v in day]
    unreadable = sum(v is None and start <= t < end for t, v in readings)
    return {
        "date": start.date().isoformat(), "day_runs": "midnight to midnight NZST (+12:00)",
        "readings": len(values), "unreadable_readings": unreadable, "longest_gap_hours": round(gap, 1),
        "complete": bool(len(values) >= 12 and gap <= 2 and possible and not unreadable),
        "mean_l_s": round(statistics.fmean(values), 1) if values else None,
        "median_l_s": round(statistics.median(values), 1) if values else None,
    }


# --- Canterbury -----------------------------------------------------------

def parse_canterbury_sites(payload) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise SourceChanged("Canterbury site list has no features")
    if payload.get("exceededTransferLimit"):
        raise SourceChanged("Canterbury site list was cut short by the server")
    sites = []
    for feature in payload["features"]:
        row, point = feature.get("attributes") or {}, feature.get("geometry") or {}
        if not {"ReferenceNo", "Waterway", "Location", "ReferenceSystem", "IsActive"} <= set(row):
            raise SourceChanged("Canterbury site list fields have changed")
        if tidy(row["IsActive"]) != "Yes" or not tidy(row["ReferenceNo"]):
            continue
        waterway, place = tidy(row["Waterway"]), tidy(row["Location"])
        method = tidy(row["ReferenceSystem"])
        kind = "groundwater_level" if method == "Wells" else "lake_level" if waterway.startswith("Lake ") else "flow"
        sites.append({"id": tidy(row["ReferenceNo"]), "name": f"{waterway} @ {place}", "kind": kind,
                      "method": method, "lat": number(point.get("y")), "lon": number(point.get("x"))})
    if not sites:
        raise SourceChanged("Canterbury site list is empty")
    return sites


def fetch_canterbury_sites() -> list[dict]:
    query = urllib.parse.urlencode({"where": "IsActive='Yes'", "outFields": "ReferenceNo,Waterway,Location,ReferenceSystem,IsActive",
                                    "outSR": 4326, "resultRecordCount": 1000, "f": "json"})
    return parse_canterbury_sites(fetch_json(f"{COUNCILS['canterbury']['sites_url']}?{query}"))


def _band_label(text: str) -> str:
    match = re.match(r"\s*(?:band\s*)?([0-9]+[a-z]?)\b", text, re.I)
    return match.group(1).lower() if match else tidy(text).casefold()


CANTERBURY_READING = {
    "flow": ("m3/s", "The feed states no unit; the council reports river flow in m3/s."),
    "lake_level": ("m above sea level", "This is a lake level, not a flow. The feed states no unit."),
    "groundwater_level": ("m", "This is a groundwater depth, not a flow. The feed states no unit."),
}


def parse_canterbury(payload, site: dict, band: str | None, now: datetime) -> list[dict]:
    if not isinstance(payload, dict) or "data" not in payload:
        raise SourceChanged("Canterbury restriction feed has no data element")
    items = (payload["data"] or {}).get("item") if isinstance(payload["data"], (dict, type(None))) else None
    if isinstance(items, dict):  # a single row is not wrapped in a list
        items = [items]
    if not items:
        return [record("canterbury", site, now, unknown_reasons=["The council's restriction feed has no rows for this site."])]
    needed = {"RestrictionDate", "SiteNo", "BandNo", "BandDescription", "AssessedFlow", "BandAllocation"}
    rows = []
    for item in items:
        if not needed <= set(item):
            raise SourceChanged("Canterbury restriction feed fields have changed")
        if tidy(item["SiteNo"]).casefold() != site["id"].casefold():
            raise SourceChanged("Canterbury restriction feed answered for a different site")
        try:
            day = datetime.fromisoformat(item["RestrictionDate"])
        except (TypeError, ValueError) as exc:
            raise SourceChanged("unreadable RestrictionDate in Canterbury feed") from exc
        if day.tzinfo is None:
            raise SourceChanged("Canterbury RestrictionDate has no offset")
        rows.append({"day": day.astimezone(NZ).date(), "stamp": item["RestrictionDate"], "band_no": tidy(item["BandNo"]),
                     "band": tidy(item["BandDescription"]), "flow": number(item["AssessedFlow"]), "percent": number(item["BandAllocation"])})

    today = now.astimezone(NZ).date()
    known = sorted({(r["band_no"], r["band"]) for r in rows}, key=lambda b: (len(b[0]), b[0]))
    if band is not None:
        chosen = [b for b in known if tidy(band).casefold() == b[1].casefold()] or [b for b in known if _band_label(band) == _band_label(b[1])]
        if not chosen:
            raise BadRequest(f"no band '{band}' at this site. The council's bands are: " + "; ".join(b[1] for b in known))
    else:
        # A band without a row today may be banned, so it is answered as unknown and never left out.
        chosen = known

    flows_today = {r["flow"] for r in rows if r["day"] == today}
    unchanged_since = _unchanged_since(rows, today)
    results = []
    for band_no, name in chosen:
        mine = [r for r in rows if (r["band_no"], r["band"]) == (band_no, name)]
        todays = [r for r in mine if r["day"] == today]
        tomorrow = [r for r in mine if r["day"] == today + timedelta(days=1)]
        latest = max((r for r in mine if r["day"] <= today), key=lambda r: r["day"], default=None)
        reasons, warnings = [], []
        if latest is None:
            reasons.append("The feed has no row for today or earlier for this band.")
        elif not todays:
            reasons.append(f"The newest row for this band is {latest['day'].isoformat()}, not today ({today.isoformat()}).")
        if len({(r["percent"], r["flow"]) for r in todays}) > 1:
            reasons.append("The feed has conflicting rows for this band today.")
        if len(flows_today) > 1:
            reasons.append("The feed gives different assessed values for this site today.")
        percent = latest["percent"] if latest else None
        value = latest["flow"] if latest else None
        if latest and (percent is None or not 0 <= percent <= 100):
            reasons.append("The published allocation is missing or is not between 0 and 100 percent.")
        if latest and value is None:
            reasons.append("The published assessed value is missing.")
        if value is not None and site["kind"] == "flow" and not 0 <= value * 1000 <= MAX_FLOW_L_S:
            reasons.append(f"The assessed flow ({value:g}) is not a possible flow.")
        reading = None
        if latest and value is not None:
            unit, basis = CANTERBURY_READING[site["kind"]]
            reading = {"kind": site["kind"], "value": value, "unit": unit, "unit_basis": basis,
                       "time": latest["stamp"], "time_precision": "date",
                       "time_note": "This is the council's restriction date. The feed does not say when the value was measured."}
        if todays and reading and unchanged_since and (today - unchanged_since).days >= 3:
            reading["unchanged_since"] = unchanged_since.isoformat()
            warnings.append(f"The assessed value has not changed since {unchanged_since.isoformat()}, so it is probably carried forward from an old measurement.")
        if band_no != _band_label(name):
            warnings.append(f"The council's internal band number is {band_no}, but its band name is '{name}'. Match the name on the consent.")
        next_day = None
        if any(r["percent"] is None or not 0 <= r["percent"] <= 100 for r in tomorrow):
            warnings.append("The feed has a row for tomorrow, but its allocation is missing or is not between 0 and 100 percent, so tomorrow is unknown.")
        elif len({(r["percent"], r["flow"]) for r in tomorrow}) == 1:
            next_day = {"restriction_date": tomorrow[0]["stamp"], "allocation_percent": tomorrow[0]["percent"], "assessed_value": tomorrow[0]["flow"],
                        "note": "The council's figure for tomorrow. It is not today's status."}
            if tomorrow[0]["percent"] != percent:
                warnings.append(f"The council has already published a different allocation for tomorrow: {tomorrow[0]['percent']}%.")
        elif tomorrow:
            warnings.append("The feed has conflicting rows for tomorrow.")
        status = UNKNOWN
        if not reasons:
            status = RESTRICTED if percent == 0 else NOT_RESTRICTED if percent == 100 else PARTLY
        results.append(record(
            "canterbury", site, now, band=name, band_number=band_no, status=status,
            status_decided_by="council" if not reasons else None, unknown_reasons=reasons, warnings=warnings,
            council_published={"allocation_percent": percent, "for_date": latest["stamp"],
                               "meaning": "percent of the consented allocation the council allows on that date"} if latest else None,
            trigger_note="This feed does not publish the trigger flow for a band. See the consent.",
            reading=reading, next_day=next_day,
        ))
    return results


def _unchanged_since(rows: list[dict], today: date) -> date | None:
    by_day = {r["day"]: r["flow"] for r in rows if r["day"] <= today}
    if today not in by_day or by_day[today] is None:
        return None
    since = today
    while by_day.get(since - timedelta(days=1)) == by_day[today]:
        since -= timedelta(days=1)
    return since


def canterbury_status(query: str, band: str | None, now: datetime) -> tuple[list[dict], bool]:
    site, exact = resolve_site(query, fetch_canterbury_sites())
    url = COUNCILS["canterbury"]["source_url"] + "?" + urllib.parse.urlencode({"SiteNo": site["id"]})
    results = parse_canterbury(fetch_json(url), site, band, now)
    for item in results:
        item["source_url"] = url
    return results, exact


# --- Hawke's Bay ----------------------------------------------------------

HB_NAME = re.compile(r"^(.+?) Last Sample: (\d\d)-(\d\d)-(\d{4})$")
HB_TRIGGER = re.compile(r"(OK|Ban) - ([\d,.]+) l/s")


def parse_hawkes_bay(page: str) -> list[dict]:
    found = [t for t in tables(page) if t and [c["text"] for c in t[0]["cells"]] == ["Site Name", "Measured Flow", "Status"]]
    if len(found) != 1:
        raise SourceChanged("Hawke's Bay low flow table is missing or its columns have changed")
    sites = []
    for row in found[0][1:]:
        cells = row["cells"]
        name = HB_NAME.match(cells[0]["text"]) if len(cells) == 3 else None
        if not name:
            raise SourceChanged("Hawke's Bay low flow table has a row in a new format")
        try:
            sampled = date(int(name[4]), int(name[3]), int(name[2]))
        except ValueError as exc:
            raise SourceChanged("Hawke's Bay low flow table has an impossible date") from exc
        status = cells[2]["text"].replace("View Historic Bans", "").strip()
        triggers = [(word, number(value)) for word, value in HB_TRIGGER.findall(status)]
        readable = not HB_TRIGGER.sub("", status).strip() and all(v is not None for _, v in triggers)
        colours = [{"lf_green.png": "OK", "lf_red.png": "Ban"}.get(i) for i in cells[2]["images"]]
        flow = re.fullmatch(r"(-?[\d,.]+) l/s", cells[1]["text"])
        sites.append({"id": None, "name": name[1], "sampled": sampled, "flow": number(flow[1]) if flow else None,
                      "triggers": triggers, "readable": readable, "icons_agree": colours == [w for w, _ in triggers]})
    if not sites:
        raise SourceChanged("Hawke's Bay low flow table is empty")
    return sites


def hawkes_bay_records(sites: list[dict], site: dict, band: str | None, now: datetime) -> list[dict]:
    today = now.astimezone(NZ).date()
    age = (today - site["sampled"]).days
    stamp = datetime(site["sampled"].year, site["sampled"].month, site["sampled"].day, tzinfo=NZ).isoformat()
    reasons, warnings = [], []
    if age < 0:
        reasons.append("The last sample is dated in the future.")
    elif age > 1:
        reasons.append(f"The council last assessed this site on {site['sampled'].isoformat()}, {age} days ago.")
    if site["flow"] is None:
        reasons.append("The measured flow is missing or unreadable.")
    elif not 0 <= site["flow"] <= MAX_FLOW_L_S:
        reasons.append(f"The measured flow ({site['flow']:g} l/s) is not a possible flow.")
    if not site["readable"]:
        reasons.append("The status text is in a new format.")
    elif not site["icons_agree"]:
        reasons.append("The status words and the status colours disagree.")
    twins = [s["name"] for s in sites if s is not site and s["sampled"] == site["sampled"] and s["flow"] == site["flow"] and (site["flow"] or 0) >= 100]
    if twins:
        warnings.append(f"The council shows the same flow on the same date at {', '.join(twins)}. It may be a placeholder.")
    if "(OLD)" in site["name"].upper():
        warnings.append("The council labels this site '(OLD)'. Check the consent for the site that applies.")
    reading = None
    if site["flow"] is not None:
        reading = {"kind": "flow", "value": site["flow"], "unit": "l/s", "time": stamp, "time_precision": "date",
                   "time_note": "The council publishes the sample date but not the time of day."}
    if not site["triggers"]:
        return [record("hawkes-bay", site, now, unknown_reasons=reasons + ["The council lists no trigger flow for this site."], warnings=warnings, reading=reading)]
    chosen = site["triggers"]
    if band is not None:
        wanted = number(re.sub(r"\s*l/s\s*$", "", band, flags=re.I))
        chosen = [t for t in chosen if t[1] is not None and t[1] == wanted]
        if not chosen:
            raise BadRequest(f"no trigger '{band}' at this site. In l/s, the council lists: " + "; ".join(f"{t[1]:g}" for t in site["triggers"] if t[1] is not None))
    results = []
    for word, trigger in chosen:
        own, notes = list(reasons), list(warnings)
        states = {w for w, t in site["triggers"] if t == trigger}
        if len(states) > 1:
            own.append("The council lists this trigger as both OK and Ban.")
        if trigger is not None and site["flow"] is not None:
            if (word == "OK" and site["flow"] < trigger) or (word == "Ban" and site["flow"] > trigger):
                own.append(f"The council says {word}, but the measured flow is on the other side of the trigger.")
            if 0 <= site["flow"] - trigger <= 1:
                notes.append("The flow is within 1 l/s above the trigger, which may be a manual setting. Check with the council.")
        results.append(record(
            "hawkes-bay", site, now, band=f"{trigger:g} l/s trigger" if trigger is not None else None,
            status=RESTRICTED if word == "Ban" else NOT_RESTRICTED, status_decided_by="council",
            unknown_reasons=own, warnings=notes, council_published={"label": word, "for_date": stamp},
            trigger={"value": trigger, "unit": "l/s"} if trigger is not None else None,
            trigger_note="Several trigger flows can share a site. The consent says which one applies." if len(site["triggers"]) > 1 else None,
            reading=reading,
        ))
    return results


def hawkes_bay_status(query: str, band: str | None, now: datetime) -> tuple[list[dict], bool]:
    sites = parse_hawkes_bay(fetch_text(COUNCILS["hawkes-bay"]["source_url"]))
    site, exact = resolve_site(query, sites)
    return hawkes_bay_records(sites, site, band, now), exact


def parse_hawkes_bay_map(page: str) -> dict[str, tuple[float, float]]:
    pairs = re.findall(r"new google\.maps\.LatLng\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\);\s*var marker\d+ = new MarkerWithLabel\(\{.*?labelContent: \"([^\"]+)\"", page, re.S)
    if not pairs:
        raise SourceChanged("Hawke's Bay map has no site markers in the reviewed format")
    return {tidy(html.unescape(name)): (float(lat), float(lon)) for lat, lon, name in pairs}


# --- Horizons -------------------------------------------------------------

HZ_LABELS = {
    "Sites not in restriction": NOT_RESTRICTED,
    "Sites nearing restriction levels": NEARING,
    "Sites in restriction": RESTRICTED,
}


def parse_horizons(page: str) -> list[dict]:
    found = tables(page)
    legend = [t for t in found if t and t[0]["cells"] and t[0]["cells"][0]["text"] == "Legend (Shading)"]
    detail = [t for t in found if t and [c["text"] for c in t[0]["cells"]][:2] == ["Flow site", "Latest flow (l/s)"]]
    if len(legend) != 1 or len(detail) != 1:
        raise SourceChanged("Horizons restriction tables are missing or their columns have changed")
    shading, counts = {}, {}
    for row in legend[0][1:]:
        label = row["cells"][0]["text"] if row["cells"] else ""
        if label in HZ_LABELS:
            shading[row["class"]] = label
            counts[label] = number(row["cells"][1]["text"])
    if set(shading.values()) != set(HZ_LABELS):
        raise SourceChanged("Horizons legend has changed, so row shading cannot be read")
    sites = []
    for row in detail[0][1:]:
        if len(row["cells"]) != 3 or not row["cells"][0]["text"]:
            raise SourceChanged("Horizons restriction table has a row in a new format")
        text, shade = row["cells"][1]["text"], row["class"]
        no_data = text == "No site / data"
        if not no_data and number(text) is None:
            raise SourceChanged(f"Horizons flow is not a number: {text[:40]!r}")
        if shade not in shading and not (no_data and shade == "--info"):
            raise SourceChanged(f"Horizons table uses unreviewed shading {shade!r}")
        sites.append({"id": None, "name": row["cells"][0]["text"], "flow": None if no_data else number(text), "label": None if no_data else shading[shade],
                      "cell_agrees": no_data or row["cells"][0]["class"] == shade})
    if not sites:
        raise SourceChanged("Horizons restriction table is empty")
    # The council counts "No site / data" rows as not in restriction.
    tally = {label: sum(s["label"] == label for s in sites) for label in HZ_LABELS}
    tally["Sites not in restriction"] += sum(s["label"] is None for s in sites)
    for site in sites:
        site["totals_agree"] = tally == counts
    return sites


def horizons_record(sites: list[dict], site: dict, readings: list | None, flow_error: str | None, now: datetime) -> dict:
    """The page carries no date, so its status is only used when the council's flow server backs it up."""
    published = {"label": site["label"], "flow_l_s": site["flow"], "for_date": None, "note": "The council's page has no date or time."}
    note = "This page does not publish trigger flows. See the consent."
    if site["label"] is None:
        return record("horizons", site, now, council_published=published, trigger_note=note, unknown_reasons=["The council's table says 'No site / data' for this site."])
    reasons, reading = [], None
    if not site["cell_agrees"]:
        reasons.append("The row and cell shading disagree.")
    if not site["totals_agree"]:
        reasons.append("The council's site totals do not match its own table.")
    flow = site["flow"]
    river = site["name"].split(" at ")[0].casefold()
    others = [s["flow"] for s in sites if s is not site and s["name"].split(" at ")[0].casefold() == river and s["flow"]]
    if not 0 <= flow <= HORIZONS_MAX_FLOW_L_S or (others and flow > 100 * min(others)):
        reasons.append(f"The council's table shows {flow:,.0f} l/s, which is not a believable flow at this site.")
    if readings is None:
        reasons.append(f"The page has no date, and the council's flow server could not be used to date it ({flow_error}).")
    else:
        reading, problems = judge_flow(readings, now)
        reasons += problems
        if not problems:
            # A match with an older flow would let a page that stopped updating pass for current.
            values = [v for t, v in readings if v is not None and t >= readings[-1][0] - timedelta(hours=1)]
            # One reading has to match: a flow between two of them was never measured in that hour.
            if not any(v * 0.95 - 1 <= flow <= v * 1.05 + 1 for v in values):
                reasons.append(f"The table shows {flow:g} l/s, which matches no reading in the flow server's latest hour (it ranged from {min(values):.0f} to {max(values):.0f} l/s), so the page may be out of date.")
    return record("horizons", site, now, status=HZ_LABELS[site["label"]], status_decided_by="council", unknown_reasons=reasons,
                  council_published=published, trigger_note=note, reading=reading)


def horizons_status(query: str, band: str | None, now: datetime) -> tuple[list[dict], bool]:
    if band is not None:
        raise BadRequest("Horizons publishes one status per site and no bands. Leave out --band.")
    sites = parse_horizons(fetch_text(COUNCILS["horizons"]["source_url"]))
    site, exact = resolve_site(query, sites)
    readings, error = None, None
    if site["label"] is not None:
        readings, error = _try_flow("horizons", site["name"], now - timedelta(hours=24), now)
    return [horizons_record(sites, site, readings, error, now)], exact


def _try_flow(council: str, site: str, start: datetime, end: datetime) -> tuple[list | None, str | None]:
    try:
        return fetch_hilltop(council, site, start, end), None
    except nzfetch.Blocked:
        return None, "it refused this network"
    except nzfetch.FetchError:
        return None, "it could not be reached"
    except SourceChanged as exc:
        return None, str(exc)


# --- Wellington -----------------------------------------------------------

GW_HEADER = ["Catchment", "List of consents", "Real time monitoring site", "Restrictions that apply to most water take consent holders"]
GW_LABEL = re.compile(r"(No restrictions|Partial restrictions and Full restrictions|Partial restrictions|Full restrictions)", re.I)
GW_FLOW = r"([\d,.]+) l/sec \(([\d.]+) ?m ?3 ?/sec\)"


def irrigation_season(day: date) -> str:
    first = day.year if day.month >= 7 else day.year - 1
    return f"{first}-{first + 1}"


def parse_wellington_cutoffs(text: str) -> tuple[list[dict], list[str]]:
    """Read '... when flow less than 250 l/sec (0.25m3/sec)' clauses, or explain why not."""
    if "l/sec" not in text:
        return [], [f"The council gives no single cut-off here: '{text}'."]
    parts = GW_LABEL.split(text)
    cutoffs, clear, seen = [], [], 0
    for label, clause in zip(parts[1::2], parts[2::2]):
        for word, litres, cubic in re.findall(r"(above|less than|below) " + GW_FLOW, clause):
            seen += 1
            flow, check = number(litres), number(cubic)
            if flow is None or check is None or abs(flow - check * 1000) > max(1.0, flow * 0.01):
                return [], ["The council's page gives a cut-off whose l/s and m3/s figures disagree."]
            if word == "above":
                clear.append((label.lower(), flow))
            else:
                cutoffs.append({"rule": label.lower(), "applies_when_flow_is_below_l_s": flow,
                                "applies_to": "some consents" if "some consents" in clause else "most consents"})
    if parts[0].strip() or not cutoffs or seen != text.count("l/sec"):
        return [], ["The council's cut-off wording is in a new format."]
    main = [c["applies_when_flow_is_below_l_s"] for c in cutoffs if c["applies_to"] == "most consents"]
    if any(f not in main for _, f in clear) or not main:
        return [], ["The council's cut-off wording contradicts itself."]
    return cutoffs, []


def parse_wellington(page: str) -> list[dict]:
    seasons = set(re.findall(r"water restrictions for the (\d{4}-\d{4}) irrigation season", tidy(re.sub(r"<[^>]+>", " ", page))))
    rows = []
    for table in tables(page):
        header = None
        for row in table:
            texts = [c["text"] for c in row["cells"]]
            if texts and texts[0] == "Catchment":
                header = [t.replace("monitoring sites", "monitoring site") for t in texts]
                if header != GW_HEADER:
                    raise SourceChanged("Wellington restriction table columns have changed")
                continue
            if header is None or not any(texts):
                continue
            if len(texts) != 4:
                raise SourceChanged("Wellington restriction table has a row in a new format")
            links = [urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get("site", [None])[0] for u in row["cells"][2]["links"]]
            if any(links) and not all(links):
                raise SourceChanged("Wellington restriction table has a site link in a new format")
            names = links if any(links) else [texts[2]]
            for name in names:
                rows.append({"name": tidy(name), "monitored": bool([n for n in links if n]), "note": texts[2], "catchment": texts[0],
                             "takes": tidy(re.sub(r"\(PDF.*?\)", "", texts[1])), "rule": texts[3]})
    if not rows or not seasons:
        raise SourceChanged("Wellington restriction tables or their season are missing")
    for row in rows:
        row["season"] = sorted(seasons)[0] if len(seasons) == 1 else None
    return rows


def wellington_sites(rows: list[dict]) -> list[dict]:
    seen = {}
    for row in rows:
        if row["name"].lower().startswith("no real time"):
            row["name"] = f"{row['catchment']} (no real time site)"
        seen.setdefault(row["name"], {"id": None, "name": row["name"], "monitored": row["monitored"]})
    return list(seen.values())


def flow_against_cutoffs(readings, error, now) -> tuple[dict | None, dict | None, list[str]]:
    if readings is None:
        return None, None, [f"The council's flow server gave no reading ({error})."]
    reading, problems = judge_flow(readings, now)
    return reading, previous_day(readings, now), problems


def wellington_records(rows: list[dict], site: dict, band: str | None, readings, error, now: datetime) -> list[dict]:
    mine = [r for r in rows if r["name"] == site["name"]]
    if band is not None:
        words = set(tokens(band))
        chosen = [r for r in mine if words and words <= set(tokens(f"{r['catchment']} {r['takes']}"))]
        if not chosen:
            raise BadRequest(f"no '{band}' at this site. The council lists: " + "; ".join(f"{r['catchment']}, {r['takes'].lower()}" for r in mine))
        mine = chosen
    season = irrigation_season(now.astimezone(NZ).date())
    results = []
    for row in mine:
        cutoffs, reasons = parse_wellington_cutoffs(row["rule"])
        if row["season"] != season:
            reasons.insert(0, f"The council's page is for the {row['season'] or 'unclear'} season, not {season}.")
        if "recommissioned" in row["note"].lower() or not site["monitored"]:
            reasons.append(f"The council lists no working flow site here: '{row['note']}'.")
            reading = day = None
        else:
            reading, day, problems = flow_against_cutoffs(readings, error, now)
            reasons += problems
        results.append(record(
            "wellington", site, now, band=f"{row['catchment']}, {row['takes'].lower()}", status=NOT_DECLARED, unknown_reasons=reasons,
            council_published={"rule_text": row["rule"], "season": row["season"]}, trigger=cutoffs or None,
            trigger_note="These cut-offs apply to most consents, not all. The council works out the compliance flow after midnight and applies it from 9am for 24 hours; it does not say which average it uses.",
            reading=reading, previous_day_flow=day,
        ))
    return results


def wellington_status(query: str, band: str | None, now: datetime) -> tuple[list[dict], bool]:
    rows = parse_wellington(fetch_text(COUNCILS["wellington"]["source_url"]))
    site, exact = resolve_site(query, wellington_sites(rows))
    readings, error = (None, "no site")
    if site["monitored"]:
        readings, error = _try_flow("wellington", site["name"], _yesterday(now), now)
    return wellington_records(rows, site, band, readings, error, now), exact


def _yesterday(now: datetime) -> datetime:
    return now.astimezone(NZST).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)


# --- Gisborne -------------------------------------------------------------

GDC_SITES = [
    {"id": None, "name": "Waipaoa River at Kanakanaia", "heading": "Waipaoa River"},
    {"id": None, "name": "Te Arai River at Pykes Weir", "heading": "Te Arai River"},
]


def parse_gisborne(page: str) -> dict[str, dict[str, dict]]:
    """Return {site: {block: {flow, text}}}. The page states each cut-off twice; both must agree."""
    result = {}
    for site in GDC_SITES:
        match = re.search(rf"<h3[^>]*>\s*{site['heading']}\s*</h3>(.*?)(?=<h3|<!--\.page-content)", page, re.S | re.I)
        if not match:
            raise SourceChanged(f"Gisborne page has no {site['heading']} section")
        text = tidy(html.unescape(re.sub(r"<[^>]+>", " ", match[1])))
        caps = re.findall(r"\b([AB]) Block allocation cap of [\d,]+ l/s (?:\(instantaneous take\) starting at|and a minimum flow of) ([\d,]+) l/s", text)
        stops = re.findall(r"\b([AB]) Block (?:\w+ )?allocation,? you must stop (?:using water when the (?:river )?flow (?:at \w+ )?reaches|at) ([\d,]+) litres per second", text)
        first, second = {b: number(v) for b, v in caps}, {b: number(v) for b, v in stops}
        if len(caps) != 2 or len(stops) != 2 or set(first) != {"A", "B"}:
            raise SourceChanged(f"Gisborne cut-off wording for {site['heading']} has changed")
        if first != second:
            raise SourceChanged(f"Gisborne page gives two different cut-offs for {site['heading']}")
        sentences = [x.strip() for x in re.split(r"(?<=\.)\s", text)]
        result[site["name"]] = {
            block: {"flow": flow, "text": " ".join(x for x in sentences if f"{block} Block" in x)} for block, flow in first.items()
        }
    return result


def gisborne_records(site: dict, cutoffs: dict | None, cutoff_error: str | None, band: str | None, readings, error, now: datetime) -> list[dict]:
    blocks = ["A", "B"]
    if band is not None:
        wanted = re.sub(r"\bblock\b", "", band, flags=re.I).strip().upper()
        if wanted not in blocks:
            raise BadRequest(f"no '{band}' at this site. The council lists A block and B block.")
        blocks = [wanted]
    reading, day, problems = flow_against_cutoffs(readings, error, now)
    if day is not None and not day["complete"]:
        problems.append("The previous day's flow record is incomplete, and the council uses the previous day's flow.")
    if cutoffs is None:
        problems.insert(0, f"The council's cut-off page could not be read ({cutoff_error}).")
    results = []
    for block in blocks:
        stop = cutoffs[block]["flow"] if cutoffs else None
        results.append(record(
            "gisborne", site, now, band=f"{block} block", status=NOT_DECLARED, unknown_reasons=list(problems),
            council_published={"rule_text": cutoffs[block]["text"], "for_date": None, "note": "The council's cut-off page has no date."} if cutoffs else None,
            trigger=[{"rule": "stop taking", "applies_when_flow_is_at_or_below_l_s": stop, "applies_to": f"{block} block"}] if cutoffs else None,
            trigger_note="The council works out its own take status after midnight from the previous day's median flow (the mean at tidal sites). That status is not in a readable feed.",
            reading=reading, previous_day_flow=day,
        ))
    return results


def gisborne_status(query: str, band: str | None, now: datetime) -> tuple[list[dict], bool]:
    site, exact = resolve_site(query, GDC_SITES)
    cutoffs, problem = None, None
    try:
        cutoffs = parse_gisborne(fetch_text(COUNCILS["gisborne"]["source_url"]))[site["name"]]
    except nzfetch.Blocked:
        problem = "it refused this network; it may work from New Zealand"
    except nzfetch.FetchError:
        problem = "it could not be reached"
    except SourceChanged as exc:
        problem = str(exc)
    readings, error = _try_flow("gisborne", site["name"], _yesterday(now), now)
    return gisborne_records(site, cutoffs, problem, band, readings, error, now), exact


# --- shared entry points --------------------------------------------------

STATUS = {
    "canterbury": canterbury_status,
    "wellington": wellington_status,
    "horizons": horizons_status,
    "gisborne": gisborne_status,
    "hawkes-bay": hawkes_bay_status,
}


def list_sites(council: str) -> list[dict]:
    if council == "canterbury":
        return fetch_canterbury_sites()
    if council == "hawkes-bay":
        return parse_hawkes_bay(fetch_text(COUNCILS[council]["source_url"]))
    if council == "horizons":
        return parse_horizons(fetch_text(COUNCILS[council]["source_url"]))
    if council == "wellington":
        return wellington_sites(parse_wellington(fetch_text(COUNCILS[council]["source_url"])))
    return [dict(s) for s in GDC_SITES]


def list_sites_with_points(council: str) -> list[dict]:
    sites = list_sites(council)
    if council != "canterbury":
        points = parse_hawkes_bay_map(fetch_text(COUNCILS[council]["map_url"])) if council == "hawkes-bay" else fetch_hilltop_sites(council)
        for site in sites:
            site["lat"], site["lon"] = points.get(site["name"], (None, None))
    return sites
