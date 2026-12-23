#!/usr/bin/env python3
"""River, rainfall, soil moisture and groundwater readings from council gauges.

Reads the public Hilltop servers of eleven New Zealand councils. Read-only, no
authentication. Hilltop prints times without an offset; this CLI adds the one each
server really uses (NZ standard time all year, except the West Coast, whose gauges
disagree). Arbitrary endpoints are not accepted.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nzfetch  # noqa: E402
from councils import (  # noqa: E402
    CONFIG, COUNCILS, MODELLED, PRIVATE_COLLECTION, PRIVATE_MEASUREMENT, key_for, public_name,
)

DEFAULT_BASE = COUNCILS["gwrc"][1]
VERIFIED = "2026-12-22"
NZST = timezone(timedelta(hours=12))
NZ = ZoneInfo("Pacific/Auckland")
# A clock a few minutes fast is normal; anything further ahead is a forecast or fault.
FUTURE_SLACK = timedelta(minutes=10)
MIN_COMPARE_YEARS = 3
MIN_DAY_SHARE = 0.95


def source_name(base: str) -> str:
    for title, council_url in COUNCILS.values():
        if council_url == base:
            return f"{title} Hilltop server"
    host = urllib.parse.urlparse(base).hostname or base
    return f"Hilltop server at {host}"


# Known Hilltop error templates for bad site/measurement input. Matched as
# prefixes so an echoed user-supplied name at the end of the message cannot
# influence classification.
INVALID_INPUT_PREFIXES = (
    "no data for site",
    "no measurements available",
    "no data source for",
    "no collection",
    "unknown",
    "invalid",
)


ERROR_TYPES = {2: "invalid_input", 4: "blocked", 5: "upstream_unavailable", 6: "schema_failure", 7: "unsupported_operation"}
# Private site labels typed or resolved this run, with what to print instead.
_SCRUB: list[tuple[str, str]] = []
_ERROR_JSON: dict[str, str] | None = None


class HilltopError(Exception):
    """A failed Hilltop request, with the exit code it maps to."""

    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


def scrub(text: str) -> str:
    for private, shown in _SCRUB:
        text = text.replace(private, shown).replace(urllib.parse.quote(private, safe=""), urllib.parse.quote(shown, safe=""))
    return text


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def die(message: str, code: int = 1) -> None:
    message = scrub(message)
    if _ERROR_JSON is not None:
        meta = {**_ERROR_JSON, "retrieved_at": utc_now().isoformat(timespec="seconds").replace("+00:00", "Z")}
        error = {"code": code, "type": ERROR_TYPES.get(code, "invalid_input"), "message": message}
        print(json.dumps({"meta": meta, "results": [], "error": error}, ensure_ascii=False))
    print(f"gwrc-hilltop-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def hilltop_url(base: str, request: str, **params: str | None) -> str:
    query = {"Service": "Hilltop", "Request": request}
    query.update({k: v for k, v in params.items() if v is not None})
    # Hilltop does not decode "+" as a space in every request type; use %20.
    return base + "?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)


def request_root(url: str, base: str) -> ET.Element:
    if base not in {council_url for _, council_url in COUNCILS.values()}:
        raise HilltopError("unsupported Hilltop server: choose a verified server with --council", 2)
    host = urllib.parse.urlparse(base).hostname
    try:
        text = nzfetch.fetch_text(url, timeout=45, accept="application/xml,text/xml,*/*", allowed_hosts=[host])
    except nzfetch.RateLimited as exc:
        raise HilltopError(f"network error: rate_limited: retry_after={exc.retry_after}: {exc}", 4) from exc
    except nzfetch.Blocked as exc:
        raise HilltopError(f"network error: {exc}", 4) from exc
    except nzfetch.FetchError as exc:
        raise HilltopError(f"upstream unavailable: {exc}", 5) from exc
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise HilltopError(f"source schema failure: Hilltop response was not valid XML: {exc}", 6) from exc
    if root.tag not in ("Hilltop", "HilltopServer", "HilltopProject"):
        raise HilltopError(f"source schema failure: expected a Hilltop document, got <{root.tag}>", 6)
    error = root.findtext("Error")
    if error:
        message = error.strip()
        code = 2 if message.lower().startswith(INVALID_INPUT_PREFIXES) else 5
        raise HilltopError(f"Hilltop error: {message}", code)
    return root


def fetch_root(url: str, base: str) -> ET.Element:
    try:
        return request_root(url, base)
    except HilltopError as exc:
        die(str(exc), exc.code)
        raise  # unreachable; keeps type checkers honest


# --- time ----------------------------------------------------------------------


def timezone_note(key: str) -> str:
    if CONFIG[key].get("clock") == "mixed":
        return (
            "mixed: this council's gauges disagree, some on NZ standard time and some on daylight time. "
            "While daylight saving is on, a time without an offset could be either, so it may be an hour older than it looks"
        )
    return "NZ standard time (UTC+12:00) all year; an hour behind the clock on the wall during daylight saving"


def stamp(key: str, raw: str | None, now: datetime | None = None) -> dict[str, Any]:
    """Give a server time its offset and age. Naive input is in the server's clock.

    On a mixed clock an ambiguous time keeps no offset, and age_hours is the older
    of the two readings so a gauge is never reported fresher than it may be.
    """
    now = now or utc_now()
    try:
        when = datetime.fromisoformat((raw or "").replace("Z", "+00:00"))
    except ValueError:
        return {"time": raw, "utc": None, "age_hours": None, "certain": False}
    certain, shown = True, raw
    if when.tzinfo is None:
        standard, local = when.replace(tzinfo=NZST), when.replace(tzinfo=NZ)
        when = standard
        if CONFIG[key].get("clock") == "mixed" and local.utcoffset() != standard.utcoffset():
            when = local
            # Ahead of now as standard time, so it can only be daylight time.
            certain = standard > now + FUTURE_SLACK
        if certain:
            shown = when.isoformat()
    age = round((now - when).total_seconds() / 3600, 1)
    if -FUTURE_SLACK.total_seconds() / 3600 <= age < 0:
        age = 0.0  # a gauge clock running slightly fast
    return {"time": shown, "utc": when, "age_hours": age, "certain": certain}


def drop_future(key: str, points: list[dict[str, Any]], now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or utc_now()
    kept = []
    for point in points:
        when = stamp(key, point["time"], now)["utc"]
        if when is not None and when <= now + FUTURE_SLACK:
            kept.append(point)
    return kept


def newer_gap(key: str, block: dict[str, Any], now: datetime | None = None) -> dict[str, str]:
    """When a gauge sent a value newer than its latest usable one, but it could not be read."""
    now = now or utc_now()
    usable = drop_future(key, block["points"], now)
    unread = [stamp(key, p["time"], now) for p in drop_future(key, block["unreadable"], now)]
    newest = max(unread, key=lambda when: when["utc"], default=None)
    if newest is None or (usable and newest["utc"] <= stamp(key, usable[-1]["time"], now)["utc"]):
        return {}
    return {"newer_value_unreadable": newest["time"]}


def gap_text(row: dict[str, Any]) -> str:
    return f" [a newer value at {row['newer_value_unreadable']} could not be read]" if "newer_value_unreadable" in row else ""


# --- units ---------------------------------------------------------------------

STANDARD_UNITS = {
    "l/s": ("m3/s", 0.001), "m3/s": ("m3/s", 1.0), "m3/sec": ("m3/s", 1.0), "cumecs": ("m3/s", 1.0),
    "mm": ("m", 0.001), "m": ("m", 1.0), "metres": ("m", 1.0), "meters": ("m", 1.0),
    "%": ("%", 1.0), "percent": ("%", 1.0), "m3/m3": ("%", 100.0),
}


def standard_value(value: float, units: str | None) -> dict[str, Any]:
    """One unit per quantity so councils compare; the published value is kept beside it."""
    unit, factor = STANDARD_UNITS.get((units or "").strip().lower().replace("³", "3"), (None, None))
    if unit is None:
        return {"standard_value": None, "standard_units": None}
    return {"standard_value": round(value * factor, 6), "standard_units": unit}


def parse_site_list(root: ET.Element) -> list[dict[str, Any]]:
    sites = []
    for node in root.findall("Site"):
        sites.append(
            {
                "name": node.get("Name"),
                "latitude": parse_float(node.findtext("Latitude")),
                "longitude": parse_float(node.findtext("Longitude")),
            }
        )
    return [s for s in sites if s["name"]]


def parse_float(raw: str | None) -> float | None:
    try:
        val = float(raw) if raw else None
    except ValueError:
        return None
    return val if (val is not None and math.isfinite(val)) else None


def parse_measurement_list(root: ET.Element) -> list[dict[str, Any]]:
    rows = []
    for source in root.findall("DataSource"):
        for measurement in source.findall("Measurement"):
            rows.append(
                {
                    "data_source": source.get("Name"),
                    "measurement": measurement.get("Name"),
                    "request_as": measurement.findtext("RequestAs"),
                    "units": measurement.findtext("Units"),
                    "from": source.findtext("From"),
                    "to": source.findtext("To"),
                    "interpolation": source.findtext("Interpolation"),
                }
            )
    return rows


def select_measurement_request(rows: list[dict[str, Any]], requested: str, *, exact: bool = False) -> str:
    """Resolve a display label to the freshest matching Hilltop RequestAs name."""
    folded = requested.casefold()
    if exact:
        exact_matches = [row for row in rows if (row.get("request_as") or "").casefold() == folded]
        if exact_matches:
            return exact_matches[0]["request_as"]
        die(f"no exact RequestAs value {requested!r} at this site; use the measurements command", 2)
    matches = [row for row in rows if (row.get("measurement") or "").casefold() == folded]
    if matches:
        freshest = max(matches, key=lambda row: row.get("to") or "")
        return freshest.get("request_as") or freshest.get("measurement") or requested
    request_matches = [row for row in rows if (row.get("request_as") or "").casefold() == folded]
    if request_matches:
        return request_matches[0]["request_as"]
    return requested


def parse_time_series(root: ET.Element) -> list[dict[str, Any]]:
    """Parse GetData responses into one row per site/data-source block."""
    blocks = []
    for measurement in root.findall("Measurement"):
        source = measurement.find("DataSource")
        item = source.find("ItemInfo") if source is not None else None
        points, unreadable = [], []
        data = measurement.find("Data")
        for entry in data.findall("E") if data is not None else []:
            when = entry.findtext("T")
            if when is None:
                continue
            value = parse_float(entry.findtext("I1"))
            if value is None:
                unreadable.append({"time": when})
                continue
            points.append({"time": when, "value": value})
        blocks.append(
            {
                "site": measurement.get("SiteName"),
                "data_source": source.get("Name") if source is not None else None,
                "item_name": item.findtext("ItemName") if item is not None else None,
                "units": item.findtext("Units") if item is not None else None,
                "points": points,
                "unreadable": unreadable,
            }
        )
    return blocks


def parse_collections(root: ET.Element) -> list[str]:
    names = [node.get("Name") for node in root.findall("Collection")]
    return sorted({name for name in names if name})


def summarise_block(block: dict[str, Any]) -> dict[str, Any] | None:
    """Latest value plus min/max/trend across the fetched window."""
    points = block["points"]
    if not points:
        return None
    values = [p["value"] for p in points]
    low, high = min(values), max(values)
    latest = points[-1]
    reference = points[-4] if len(points) >= 4 else points[0]
    delta = latest["value"] - reference["value"]
    threshold = max((high - low) * 0.05, 1e-9)
    if delta > threshold:
        trend = "rising"
    elif delta < -threshold:
        trend = "falling"
    else:
        trend = "steady"
    return {
        "site": block["site"],
        "measurement": block["item_name"],
        "units": block["units"],
        "latest_value": latest["value"],
        "latest_time": latest["time"],
        "window_min": low,
        "window_max": high,
        "trend": trend,
        "change_from_reference": round(delta, 4),
        "reference_time": reference["time"],
    }


def is_backup(block: dict[str, Any]) -> bool:
    site = (block["site"] or "").lower()
    source = (block["data_source"] or "").lower()
    return "backup" in site or "backup" in source


def provenance(args: argparse.Namespace, url: str) -> dict[str, Any]:
    key = key_for(args.base_url)
    return {
        "source": source_name(args.base_url),
        "source_url": url,
        "council": key,
        "publisher": COUNCILS[key][0],
        "licence": CONFIG[key]["licence"],
        "retrieved_at": utc_now().isoformat(timespec="seconds").replace("+00:00", "Z"),
        "timezone": timezone_note(key),
    }


def emit(payload: dict[str, Any], as_json: bool, lines: list[str]) -> None:
    if as_json:
        print(scrub(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)))
    else:
        if payload.get("timezone"):
            lines = [*lines, f"Times: {payload['timezone']}.", f"Source: {payload['publisher']}, {payload['source_url']}"]
        for line in lines:
            print(scrub(line))


def age_text(hours: float | None) -> str:
    if hours is None:
        return "age unknown"
    if hours > 48:
        return f"{round(hours / 24)} days old"
    return f"{hours} h old"


def resolve_site(base: str, site: str) -> str:
    """Accept the public label we print (for example 'Bore GPF106') as well as the server's name."""
    key = key_for(base)
    if CONFIG[key].get("hide") and re.search(CONFIG[key]["hide"], site):
        die("that site is a consent or water-meter record, which this skill does not return", 2)
    if not CONFIG[key].get("name"):
        return site
    shown = public_name(key, site)
    if shown == site:
        names = [s["name"] for s in parse_site_list(fetch_root(hilltop_url(base, "SiteList"), base))]
        if site not in names:
            matches = sorted({n for n in names if public_name(key, n) == site})
            if len(matches) > 1:
                die(f"{site!r} matches {len(matches)} sites on this server; it cannot be read on its own", 2)
            if matches:
                site = matches[0]
    if shown != site:
        _SCRUB.append((site, shown or "withheld site"))
    return site


def collection_blocks(args: argparse.Namespace, kind: str, **params: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Every series in a council's collections for one kind of reading."""
    key = key_for(args.base_url)
    wanted = getattr(args, "collection", None) or CONFIG[key].get(kind)
    if not wanted:
        die(f"{kind} is not available for {COUNCILS[key][0]}; councils lists what each one offers", 7)
    urls: list[str] = []
    blocks: list[dict[str, Any]] = []
    if isinstance(wanted, dict):
        measurement = wanted["measurement"]
        url = hilltop_url(args.base_url, "SiteList", Location="LatLong", Measurement=measurement)
        sites = parse_site_list(fetch_root(url, args.base_url))
        urls.append(url)
        for site in sites:
            site_url = hilltop_url(args.base_url, "GetData", Site=site["name"], Measurement=measurement, **params)
            found: list[dict[str, Any]] = []
            try:
                root = request_root(site_url, args.base_url)
                found = parse_time_series(root)
                if not found and any(node.tag != "Agency" for node in root):
                    die(f"source schema failure: the reply for {public_name(key, site['name']) or 'a site'} holds no measurement block", 6)
            except HilltopError as exc:
                if exc.code != 2:  # one empty gauge is normal, a failing server is not
                    die(str(exc), exc.code)
            # Whatever shape an empty reply takes, the site stays in the count of those without a reading.
            blocks.extend(found or [{"site": site["name"], "data_source": None, "item_name": None, "units": None, "points": []}])
        return blocks, urls
    for collection in [wanted] if isinstance(wanted, str) else wanted:
        if PRIVATE_COLLECTION.search(collection):
            die(f"collection {collection!r} holds individual water use, which this skill does not return", 7)
        url = hilltop_url(args.base_url, "GetData", Collection=collection, **params)
        urls.append(url)
        blocks.extend(parse_time_series(fetch_root(url, args.base_url)))
    expected = CONFIG[key].get("sentinels", {}).get(kind)
    usual = getattr(args, "collection", None) in (None, *CONFIG[key].get(kind, []))
    if expected and usual and not {b["site"] for b in blocks} & set(expected):
        die(
            f"source schema failure: none of the known {kind} sites came back, so the server has answered with "
            "a different data file; refusing to report its contents",
            6,
        )
    return blocks, urls


def no_reading(key: str, blocks: list[dict[str, Any]], item: re.Pattern, seen: set[str], now: datetime, label: Any = public_name) -> int:
    """Sites that belong in the list but sent nothing usable. They are counted, never dropped quietly."""
    lost = set()
    for block in blocks:
        wanted = block["item_name"] is None or item.search(block["item_name"])
        if wanted and not is_backup(block) and not MODELLED.search(f"{block['data_source']} {block['item_name']}") and not drop_future(key, block["points"], now):
            lost.add(label(key, block["site"]))
    return len(lost - seen - {None})


def select_rows(
    args: argparse.Namespace, rows: list[dict[str, Any]], max_age: float, time_field: str, what: str
) -> tuple[list[dict[str, Any]], int]:
    """Apply --search and drop old readings, failing rather than returning an empty list."""
    if not rows:
        die(f"no {what} with a usable reading came back from this collection", 5)
    if args.search:
        needle = args.search.casefold()
        rows = [r for r in rows if needle in r["site"].casefold()]
        if not rows:
            die(f"nothing among the {what} matches --search {args.search!r}; check names with the sites command", 2)
    fresh = [r for r in rows if r["age_hours"] is not None and r["age_hours"] <= max_age]
    if not fresh:
        newest = min(rows, key=lambda r: math.inf if r["age_hours"] is None else r["age_hours"])
        die(
            f"stale: {len(rows)} {what} found but none reported in the last {max_age:g} hours; the newest is "
            f"{newest['site']} at {newest[time_field]} ({age_text(newest['age_hours'])}). Read one with the latest command",
            5,
        )
    return fresh, len(rows) - len(fresh)


def cmd_councils(args: argparse.Namespace) -> None:
    rows = []
    for key, (title, url) in sorted(COUNCILS.items()):
        cfg = CONFIG[key]
        rows.append(
            {
                "key": key,
                "council": title,
                "region": cfg["region"],
                "base_url": url,
                "is_default": key == "gwrc",
                "readings": [k for k in ("rainfall", "rivers", "soil", "groundwater") if cfg.get(k)],
                "timezone": timezone_note(key),
                "licence": cfg["licence"],
            }
        )
    payload = {
        "kind": "councils",
        "note": f"servers verified {VERIFIED}; each command already knows each council's collections. "
        "Not covered: Auckland, Bay of Plenty and Otago (see akl-rainfall), Waikato, Canterbury",
        "councils": rows,
    }
    lines = ["Verified council Hilltop servers:"]
    for r in rows:
        lines.append(
            f"- {r['key']}{' (default)' if r['is_default'] else ''}: {r['council']} ({r['region']}) — "
            f"{', '.join(r['readings'])} — {r['base_url']}"
        )
    emit(payload, args.json, lines)


def cmd_collections(args: argparse.Namespace) -> None:
    url = hilltop_url(args.base_url, "CollectionList")
    names = [n for n in parse_collections(fetch_root(url, args.base_url)) if not PRIVATE_COLLECTION.search(n)]
    payload = {"kind": "collections", **provenance(args, url), "collections": names}
    emit(payload, args.json, [f"Hilltop collections: {len(names)}", *[f"- {n}" for n in names]])


def scoped_sites(args: argparse.Namespace) -> tuple[list[dict[str, Any]], list[str], int]:
    """Sites in the council's published river, rain, soil and groundwater collections."""
    key = key_for(args.base_url)
    found: dict[str, dict[str, Any]] = {}
    withheld: set[str] = set()
    urls: list[str] = []
    for kind in ("rivers", "rainfall", "soil", "groundwater"):
        wanted = CONFIG[key].get(kind) or []
        for item in [wanted] if isinstance(wanted, dict) else [{"collection": c} for c in wanted]:
            url = hilltop_url(
                args.base_url, "SiteList", Location="LatLong",
                Collection=item.get("collection"), Measurement=item.get("measurement"),
            )
            urls.append(url)
            for site in parse_site_list(fetch_root(url, args.base_url)):
                shown = bore_label(key, site["name"]) if kind == "groundwater" else public_name(key, site["name"])
                if shown is None:
                    withheld.add(site["name"])
                    continue
                row = found.setdefault(shown, {**site, "name": shown, "readings": []})
                if kind not in row["readings"]:
                    row["readings"].append(kind)
    return list(found.values()), urls, len(withheld)


def bore_label(key: str, name: str | None) -> str | None:
    """A bore's number or public place name; None when the label may name a landowner."""
    shown = public_name(key, name)
    allowed = CONFIG[key].get("groundwater_names")
    return shown if shown and (not allowed or re.search(allowed, shown)) else None


def cmd_sites(args: argparse.Namespace) -> None:
    key = key_for(args.base_url)
    url = hilltop_url(args.base_url, "SiteList", Location="LatLong", Measurement=args.measurement)
    withheld = 0
    scoped = bool(CONFIG[key].get("scoped"))
    if scoped:
        sites, urls, withheld = scoped_sites(args)
        if args.measurement:
            having = {public_name(key, s["name"]) for s in parse_site_list(fetch_root(url, args.base_url))}
            sites = [s for s in sites if s["name"] in having]
            urls.append(url)
    else:
        urls, sites = [url], []
        for site in parse_site_list(fetch_root(url, args.base_url)):
            shown = public_name(key, site["name"])
            if shown is None:
                withheld += 1
            else:
                sites.append({**site, "name": shown})
    if not sites:
        die(f"no sites found for measurement {args.measurement!r}; names are exact and case-sensitive", 2)
    if args.search:
        needle = args.search.casefold()
        sites = [s for s in sites if needle in s["name"].casefold()]
        if not sites:
            die(f"no site name contains {args.search!r} at {COUNCILS[key][0]}", 2)
    sites.sort(key=lambda s: s["name"])
    total = len(sites)
    if args.limit:
        sites = sites[: args.limit]
    payload = {
        "kind": "sites",
        **provenance(args, urls[0]),
        "source_urls": urls,
        "measurement_filter": args.measurement,
        "search": args.search,
        "total_matches": total,
        "withheld_sites": withheld,
        "scope": "river, rainfall, soil and groundwater monitoring sites only" if scoped else "every site on the server",
        "sites": sites,
    }
    lines = [f"Hilltop sites: {len(sites)} shown of {total}"]
    for s in sites:
        where = f" ({s['latitude']}, {s['longitude']})" if s["latitude"] is not None else ""
        lines.append(f"- {s['name']}{where}")
    emit(payload, args.json, lines)


def cmd_measurements(args: argparse.Namespace) -> None:
    key = key_for(args.base_url)
    site = resolve_site(args.base_url, args.site)
    url = hilltop_url(args.base_url, "MeasurementList", Site=site)
    rows = parse_measurement_list(fetch_root(url, args.base_url))
    if not rows:
        die(f"no measurements found for site {args.site!r}; check the exact name with the sites command", 2)
    public = [r for r in rows if not is_private(r)]
    if not public:
        die(f"{args.site!r} holds only water-use records, which this skill does not return", 7)
    for row in public:
        for field in ("from", "to"):
            row[field] = stamp(key, row[field])["time"] if row[field] else None
    payload = {
        "kind": "measurements", **provenance(args, url), "site": site,
        "withheld_measurements": len(rows) - len(public), "measurements": public,
    }
    lines = [f"Measurements at {site}: {len(public)}"]
    for r in public:
        units = f" [{r['units']}]" if r["units"] else ""
        request_as = r["request_as"] or r["measurement"]
        lines.append(
            f"- {r['measurement']}{units} ({r['data_source']}, {r['from']} → {r['to']}; "
            f"request as: {request_as})"
        )
    emit(payload, args.json, lines)


def is_private(row: dict[str, Any]) -> bool:
    return any(PRIVATE_MEASUREMENT.search(row.get(f) or "") for f in ("data_source", "measurement", "request_as"))


def site_measurement(args: argparse.Namespace, site: str) -> tuple[str, dict[str, Any] | None]:
    """The RequestAs name for --measurement, and its catalogue row when there is one."""
    url = hilltop_url(args.base_url, "MeasurementList", Site=site)
    rows = parse_measurement_list(fetch_root(url, args.base_url))
    resolved = select_measurement_request(rows, args.measurement, exact=getattr(args, "exact_request_as", False))
    named = [r for r in rows if (r["request_as"] or r["measurement"] or "").casefold() == resolved.casefold()]
    row = max(named, key=lambda r: r.get("to") or "") if named else None
    if PRIVATE_MEASUREMENT.search(resolved) or (row and is_private(row)):
        die(f"{resolved!r} is a water-use record, which this skill does not return", 7)
    return resolved, row


def cmd_latest(args: argparse.Namespace) -> None:
    key = key_for(args.base_url)
    site = resolve_site(args.base_url, args.site)
    resolved_measurement, _ = site_measurement(args, site)
    url = hilltop_url(
        args.base_url,
        "GetData",
        Site=site,
        Measurement=resolved_measurement,
        TimeInterval=f"PT{args.window_hours}H",
    )
    blocks = [b for b in parse_time_series(fetch_root(url, args.base_url)) if b["points"]]
    if not blocks:
        die(
            f"no observations for {args.measurement!r} at {args.site!r} in the last {args.window_hours}h; "
            "gauges upload every 2-3 hours, so try a wider --window-hours or check names with sites/measurements",
            2,
        )
    block = blocks[0]
    points = drop_future(key, block["points"])
    future = len(block["points"]) - len(points)
    if not points:
        die(f"every value for {args.measurement!r} at {args.site!r} is dated in the future: a forecast, not a reading", 5)
    latest = points[-1]
    # Hilltop resolves TimeInterval relative to the gauge's LAST record, not now,
    # so a decommissioned gauge happily answers with years-old data. Age the
    # reading against the real time and say so explicitly.
    when = stamp(key, latest["time"])
    age_hours = when["age_hours"]
    stale = age_hours is None or age_hours > args.window_hours
    modelled = bool(MODELLED.search(f"{block['data_source']} {block['item_name']}"))
    payload = {
        "kind": "latest",
        **provenance(args, url),
        "site": block["site"],
        "requested_measurement": args.measurement,
        "resolved_measurement": resolved_measurement,
        "exact_request_as": args.exact_request_as,
        "measurement": block["item_name"] or args.measurement,
        "units": block["units"],
        "window_hours": args.window_hours,
        "observations_in_window": len(points),
        "future_dated_dropped": future,
        "modelled": modelled,
        "latest_value": latest["value"],
        "latest_time": when["time"],
        "latest_data": when["time"],
        "time_certain": when["certain"],
        "age_hours": age_hours,
        "stale": stale,
        **newer_gap(key, block),
    }
    line = (
        f"{block['site']} — {payload['measurement']}: {latest['value']} {block['units'] or ''}".rstrip()
        + f" at {when['time']} ({age_text(age_hours)}, {len(points)} observations)"
        + gap_text(payload)
    )
    if modelled:
        line += " [MODELLED, not a gauge reading]"
    if stale:
        line += f" [STALE — the last reading is {age_text(age_hours)}; the gauge may be decommissioned]"
    emit(payload, args.json, [line])


def cmd_rainfall(args: argparse.Namespace) -> None:
    key = key_for(args.base_url)
    blocks, urls = collection_blocks(
        args, "rainfall", Method="Total", Interval=f"{args.hours} hours", TimeInterval=f"PT{args.hours}H"
    )
    now = utc_now()
    rows = []
    rain_name = CONFIG[key].get("rain", "Rainfall")
    for block in blocks:
        shown = public_name(key, block["site"])
        points = drop_future(key, block["points"], now)
        if is_backup(block) or not points or not shown or block["item_name"] not in (rain_name, "Rainfall"):
            continue
        when = stamp(key, points[-1]["time"], now)
        gap = newer_gap(key, block, now).get("newer_value_unreadable")
        rows.append(
            {
                "site": shown,
                "total_mm": points[-1]["value"],
                "units": block["units"] or "mm",
                "to_time": when["time"],
                "time_certain": when["certain"],
                "age_hours": when["age_hours"],
                **({"newer_total_unreadable": gap} if gap else {}),
            }
        )
    silent = no_reading(key, blocks, re.compile(f"^({re.escape(rain_name)}|Rainfall)$"), {r["site"] for r in rows}, now)
    if any(b["points"] for b in blocks) and not rows:
        die(
            f"collection {args.collection!r} contains no Rainfall series; this command expects a rainfall "
            "collection — list this server's names with the collections command",
            2,
        )
    rows, stale = select_rows(args, rows, args.hours + 6, "to_time", "rain gauges")
    rows.sort(key=lambda r: r["total_mm"], reverse=True)
    total = len(rows)
    latest_data = min(rows, key=lambda r: r["age_hours"])["to_time"]
    if args.limit:
        rows = rows[: args.limit]
    payload = {
        "kind": "rainfall",
        **provenance(args, urls[0]),
        "latest_data": latest_data,
        "hours": args.hours,
        "search": args.search,
        "total_sites": total,
        "stale_gauges_excluded": stale,
        "gauges_without_a_reading": silent,
        "gauges": rows,
    }
    lines = [
        f"Rainfall totals over {args.hours}h to each gauge's last report ({len(rows)} shown of {total} gauges, "
        f"wettest first; {stale} gauges with old data and {silent} with none left out):"
    ]
    for r in rows:
        newer = f"; a newer total at {r['newer_total_unreadable']} could not be read" if "newer_total_unreadable" in r else ""
        lines.append(f"- {r['site']}: {r['total_mm']} {r['units']} (to {r['to_time']}, {age_text(r['age_hours'])}{newer})")
    emit(payload, args.json, lines)


# Flow, Stage and their sensor variants; not "Stage 2", "Daily Compliance Flow"
# or backups, which repeat or restate the main reading.
RIVER_ITEM = re.compile(
    r"^(Stage|Flow|Water Level)(?: \((?:radar|bubbler \d|encoder|NIWA|Chart Datum)\))?$|^Wairoa Flow$", re.IGNORECASE
)


def cmd_rivers(args: argparse.Namespace) -> None:
    key = key_for(args.base_url)
    blocks, urls = collection_blocks(
        args, "rivers", Method="Average", Interval="1 hour", TimeInterval=f"PT{args.hours}H"
    )
    now = utc_now()
    best: dict[tuple[str, str], dict[str, Any]] = {}
    modelled = future = 0
    for block in blocks:
        if MODELLED.search(f"{block['data_source']} {block['item_name']}"):
            modelled += 1
            continue
        shown = public_name(key, block["site"])
        if not shown or is_backup(block) or not RIVER_ITEM.match(block["item_name"] or ""):
            continue
        points = drop_future(key, block["points"], now)
        future += len(block["points"]) - len(points)
        summary = summarise_block({**block, "site": shown, "points": points})
        if not summary:
            continue
        when = stamp(key, summary["latest_time"], now)
        summary.update(
            latest_time=when["time"],
            reference_time=stamp(key, summary["reference_time"], now)["time"],
            time_certain=when["certain"],
            age_hours=when["age_hours"],
            **standard_value(summary["latest_value"], block["units"]),
            **newer_gap(key, block, now),
        )
        if summary["latest_value"] < 0 and "flow" in summary["measurement"].lower():
            summary["warning"] = "negative flow: tidal backflow or a sensor fault, not a usable river flow"
        current = best.get((shown, summary["measurement"]))
        if current is None or (summary["age_hours"] or 0) < (current["age_hours"] or 0):
            best[(shown, summary["measurement"])] = summary
    rows = list(best.values())
    silent = no_reading(key, blocks, RIVER_ITEM, {r["site"] for r in rows}, now)
    if any(b["points"] for b in blocks) and not rows:
        die(
            f"collection {args.collection!r} contains no Stage or Flow series; this command expects a "
            "river-levels collection — list this server's names with the collections command",
            2,
        )
    rows, stale = select_rows(args, rows, args.hours + 6, "latest_time", "river sites")
    rows.sort(key=lambda r: (r["site"], r["measurement"]))
    total = len(rows)
    latest_data = min(rows, key=lambda r: r["age_hours"])["latest_time"]
    if args.limit:
        rows = rows[: args.limit]
    payload = {
        "kind": "rivers",
        **provenance(args, urls[0]),
        "source_urls": urls,
        "latest_data": latest_data,
        "hours": args.hours,
        "search": args.search,
        "total_sites": total,
        "stale_sites_excluded": stale,
        "sites_without_a_reading": silent,
        "modelled_series_excluded": modelled,
        "future_dated_values_dropped": future,
        "aggregation": "hourly averages over the window; latest_value is the most recent hourly average",
        "rivers": rows,
    }
    lines = [
        f"River and stream levels, last {args.hours}h ({len(rows)} shown of {total} series; {stale} with old data, "
        f"{silent} sites with none and {modelled} modelled series left out):"
    ]
    for r in rows:
        lines.append(
            f"- {r['site']} {r['measurement']}: {r['latest_value']} {r['units'] or ''} at {r['latest_time']}, "
            f"{age_text(r['age_hours'])} "
            f"[{r['trend']} since {r['reference_time']}; {args.hours}h range {r['window_min']}–{r['window_max']}]"
            + (f" WARNING {r['warning']}" if r.get("warning") else "") + gap_text(r)
        )
    emit(payload, args.json, lines)


SNAPSHOT = {
    "soil": {
        "item": re.compile(r"soil moisture|\bVWC\b|water filled pores", re.IGNORECASE),
        "max_age": 48,
        "what": "soil moisture sensors",
        "note": "Each sensor reads one soil at one depth, and councils publish different measures (percent by volume, "
        "or percent of soil pores filled). Compare a sensor with its own past, not with another sensor.",
    },
    "groundwater": {
        "item": re.compile(r"^(Stage|Combined Stage|Groundwater.*|(Static )?Water Level.*|Elevation Above Sea Level)$", re.IGNORECASE),
        "max_age": 45 * 24,
        "what": "groundwater bores",
        "note": "Levels are as published. Some councils measure from sea level and others from a local mark, so do not "
        "compare bores. Some are read by hand about monthly. Bores whose label may name a landowner are withheld.",
    },
}


def cmd_snapshot(args: argparse.Namespace) -> None:
    key, kind = key_for(args.base_url), args.command
    spec = SNAPSHOT[kind]
    blocks, urls = collection_blocks(args, kind)
    now = utc_now()
    best: dict[tuple[str, str], dict[str, Any]] = {}
    withheld: set[str] = set()
    for block in blocks:
        if not spec["item"].search(block["item_name"] or "") or is_backup(block):
            continue
        if MODELLED.search(f"{block['data_source']} {block['item_name']}"):
            continue
        shown = bore_label(key, block["site"]) if kind == "groundwater" else public_name(key, block["site"])
        if not shown:
            withheld.add(block["site"] or "")
            continue
        points = drop_future(key, block["points"], now)
        if not points:
            continue
        when = stamp(key, points[-1]["time"], now)
        row = {
            "site": shown,
            "measurement": block["item_name"],
            "units": block["units"],
            "latest_value": points[-1]["value"],
            **standard_value(points[-1]["value"], block["units"]),
            "latest_time": when["time"],
            "time_certain": when["certain"],
            "age_hours": when["age_hours"],
            **newer_gap(key, block, now),
        }
        current = best.get((shown, row["measurement"]))
        if current is None or row["age_hours"] < current["age_hours"]:
            best[(shown, row["measurement"])] = row
    silent = no_reading(key, blocks, spec["item"], {r["site"] for r in best.values()}, now, bore_label if kind == "groundwater" else public_name)
    rows, stale = select_rows(args, list(best.values()), args.max_age_hours, "latest_time", spec["what"])
    rows.sort(key=lambda r: (r["site"], r["measurement"]))
    total = len(rows)
    latest_data = min(rows, key=lambda r: r["age_hours"])["latest_time"]
    if args.limit:
        rows = rows[: args.limit]
    payload = {
        "kind": kind,
        **provenance(args, urls[0]),
        "source_urls": urls,
        "latest_data": latest_data,
        "search": args.search,
        "max_age_hours": args.max_age_hours,
        "total_series": total,
        "stale_series_excluded": stale,
        "sites_without_a_reading": silent,
        "withheld_sites": len(withheld),
        "note": spec["note"],
        "readings": rows,
    }
    lines = [
        f"{spec['what'].capitalize()}: {len(rows)} shown of {total} ({stale} older than {args.max_age_hours}h, "
        f"{silent} sites with no reading and {len(withheld)} withheld left out)"
    ]
    for r in rows:
        lines.append(
            f"- {r['site']} — {r['measurement']}: {r['latest_value']} {r['units'] or ''} at {r['latest_time']}, "
            f"{age_text(r['age_hours'])}{gap_text(r)}"
        )
    lines.append(spec["note"])
    emit(payload, args.json, lines)


# --- the same dates in other years ---------------------------------------------


def shift_year(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def daily_values(base: str, site: str, measurement: str, method: str, start: date, end: date) -> tuple[dict[date, float], str]:
    """One value per day, both ends included. Days the gauge missed are absent, never zero."""
    url = hilltop_url(
        base, "GetData", Site=site, Measurement=measurement, Method=method, Interval="1 day",
        From=start.isoformat(), To=(end + timedelta(days=1)).isoformat(),
    )
    days: dict[date, float] = {}
    for block in parse_time_series(request_root(url, base))[:1]:
        for point in block["points"]:
            # Hilltop stamps each day at the midnight that ends it, and adds a
            # leading row for the day before the window.
            day = (datetime.fromisoformat(point["time"]) - timedelta(seconds=1)).date()
            if start <= day <= end:
                days[day] = point["value"]
    return days, url


def same_dates(args: argparse.Namespace, start: date, end: date) -> None:
    key = key_for(args.base_url)
    if CONFIG[key].get("robots"):
        die(f"{COUNCILS[key][0]}'s robots.txt disallows automated fetching, so multi-year requests are not offered for it", 7)
    today = utc_now().astimezone(NZST).date()
    if start > end:
        die("the period must start before it ends", 2)
    if end >= today:
        die(f"the period must end on a finished day, {today - timedelta(days=1)} or earlier (NZ standard time)", 2)
    if (end - start).days >= 366:
        die("the period can be at most 366 days", 2)
    site = resolve_site(args.base_url, args.site)
    resolved, row = site_measurement(args, site)
    if row is None:
        die(f"no measurement {args.measurement!r} at {args.site!r}; list them with the measurements command", 2)
    if MODELLED.search(f"{row['data_source']} {row['measurement']}"):
        die(f"{resolved!r} is modelled, not measured", 7)
    incremental = (row.get("interpolation") or "").casefold() == "incremental"
    if args.command == "season" and not incremental:
        die(f"{resolved!r} is not a rainfall total; use compare for levels, flows and soil moisture", 2)
    # A moving total ("24 Hour Rainfall") already sums its window; adding it up counts rain many times.
    if incremental and re.search(r"\d+ ?-?(hr|hour|day)|hourly|moving|cumulative|inc total", resolved, re.IGNORECASE):
        die(f"{resolved!r} is a running total, so adding it up would count rain more than once; use the plain rainfall measurement", 2)
    if incremental and (row["units"] or "").strip().lower() != "mm":
        die(f"{resolved!r} is not measured in mm of rain, so it cannot be totalled", 2)
    method = "Total" if incremental else "Average"
    wanted = (end - start).days + 1

    def period(years_back: int) -> dict[str, Any]:
        first, last = shift_year(start, years_back), shift_year(end, years_back)
        days, url = daily_values(args.base_url, site, resolved, method, first, last)
        span = (last - first).days + 1
        value = None
        if days:
            value = round(sum(days.values()) if incremental else statistics.fmean(days.values()), 4)
        return {
            "year": last.year, "from": first.isoformat(), "to": last.isoformat(), "value": value,
            "days_with_data": len(days), "days": span, "complete": len(days) == span,
            "comparable": len(days) >= MIN_DAY_SHARE * span, "url": url,
        }

    try:
        current = period(0)
    except HilltopError as exc:
        die(str(exc), exc.code)
    if current["value"] is None:
        die(f"no {resolved!r} readings at {args.site!r} between {start} and {end}; the series runs to {stamp(key, row['to'])['time']}", 5)
    record_start = date.fromisoformat(row["from"][:10]) if row.get("from") else None
    used, excluded = [], []
    for back in range(1, args.years + 1):
        first, last = shift_year(start, back), shift_year(end, back)
        if record_start and first < record_start:
            excluded.append({"year": last.year, "reason": f"record starts {record_start}"})
            continue
        try:
            past = period(back)
        except HilltopError as exc:
            if exc.code == 4 or not str(exc).startswith("Hilltop error"):
                die(f"stopped at {last.year}, so no comparison is given: {exc}", exc.code)
            excluded.append({"year": last.year, "reason": str(exc)})
            continue
        if past["comparable"]:
            used.append(past)
        else:
            excluded.append({"year": past["year"], "reason": f"only {past['days_with_data']} of {past['days']} days recorded"})
    comparison, why_not = None, None
    if not current["comparable"]:
        why_not = f"this period has only {current['days_with_data']} of {wanted} days recorded"
    elif len(used) < MIN_COMPARE_YEARS:
        why_not = f"only {len(used)} other years have enough data; at least {MIN_COMPARE_YEARS} are needed"
    else:
        values = [p["value"] for p in used]
        mean = statistics.fmean(values)
        comparison = {
            "other_years_mean": round(mean, 4),
            "other_years_median": round(statistics.median(values), 4),
            "other_years_min": min(values),
            "other_years_max": max(values),
            "rank_from_lowest": 1 + sum(v < current["value"] for v in values),
            "rank_out_of": len(values) + 1,
        }
        if incremental and mean > 0:
            comparison["percent_of_mean"] = round(100 * current["value"] / mean)
    statistic = "total" if incremental else "mean of daily means"
    payload = {
        "kind": args.command,
        **provenance(args, current["url"]),
        "latest_data": end.isoformat() if current["days_with_data"] == wanted else None,
        "site": site,
        "measurement": resolved,
        "units": row["units"],
        "statistic": statistic,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "value": current["value"],
        "days": wanted,
        "days_with_data": current["days_with_data"],
        "complete": current["complete"],
        "years_requested": args.years,
        "years_used": len(used),
        "comparison": comparison,
        "comparison_missing_reason": why_not,
        "other_years": [{k: v for k, v in p.items() if k not in ("url", "comparable")} for p in used],
        "years_excluded": excluded,
        "note": "The gauge's own past years, not the official 1991-2020 normal. Days run midnight to midnight on the "
        "server's clock. Days with no record are left out, not counted as zero, so gaps lower a total. "
        "A replaced sensor can shift the record.",
    }
    if payload["latest_data"] is None:
        del payload["latest_data"]
    unit = row["units"] or ""
    lines = [
        f"{site} — {resolved}, {start} to {end}: {current['value']} {unit} ({statistic}; "
        f"{current['days_with_data']} of {wanted} days recorded{'' if current['complete'] else ': PARTIAL'})"
    ]
    if comparison:
        line = (
            f"Same dates in {len(used)} other years: mean {comparison['other_years_mean']} {unit}, "
            f"range {comparison['other_years_min']}–{comparison['other_years_max']}. "
            f"This year ranks {comparison['rank_from_lowest']} of {comparison['rank_out_of']} from the lowest"
        )
        if "percent_of_mean" in comparison:
            line += f", {comparison['percent_of_mean']}% of the mean"
        lines.append(line + ".")
    else:
        lines.append(f"No comparison: {why_not}.")
    lines.extend(f"- {p['year']}: {p['value']} {unit} ({p['days_with_data']} days)" for p in used)
    lines.extend(f"- {x['year']}: left out, {x['reason']}" for x in excluded)
    lines.append(payload["note"])
    emit(payload, args.json, lines)


def cmd_season(args: argparse.Namespace) -> None:
    if args.measurement is None:
        args.measurement = CONFIG[key_for(args.base_url)].get("rain", "Rainfall")
    same_dates(args, args.start, args.end or utc_now().astimezone(NZST).date() - timedelta(days=1))


def cmd_compare(args: argparse.Namespace) -> None:
    end = args.week_ending or utc_now().astimezone(NZST).date() - timedelta(days=1)
    same_dates(args, end - timedelta(days=6), end)


def iso_date(raw: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{raw!r} is not a date like 2026-09-01")


def positive_int(maximum: int):
    def parse(raw: str) -> int:
        try:
            value = int(raw)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{raw!r} is not an integer")
        if not 1 <= value <= maximum:
            raise argparse.ArgumentTypeError(f"must be between 1 and {maximum}")
        return value

    return parse


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--council", choices=sorted(COUNCILS), help="verified council Hilltop server (default gwrc)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")


def resolve_base(args: argparse.Namespace) -> None:
    global _ERROR_JSON
    if args.json:
        title, url = COUNCILS[args.council or "gwrc"]
        _ERROR_JSON = {"source_url": url, "publisher": title}
    collection = getattr(args, "collection", None)
    if collection is not None and not str(collection).strip():
        die("--collection must not be empty", 2)
    args.base_url = COUNCILS[args.council or "gwrc"][1]


def main() -> None:
    parser = argparse.ArgumentParser(description="River, rainfall, soil moisture and groundwater readings from eleven NZ councils")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("councils", help="list verified council Hilltop servers")
    s.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    s.set_defaults(func=cmd_councils, needs_base=False)

    s = sub.add_parser("collections", help="list Hilltop collection names")
    add_common(s)
    s.set_defaults(func=cmd_collections)

    s = sub.add_parser("sites", help="list monitoring sites with coordinates")
    s.add_argument("--measurement", help="only sites exposing this measurement, e.g. Flow, Rainfall, Stage")
    s.add_argument("--search", help="case-insensitive site-name filter")
    s.add_argument("--limit", type=positive_int(2000), help="maximum sites to return")
    add_common(s)
    s.set_defaults(func=cmd_sites)

    s = sub.add_parser("measurements", help="list measurements available at one site")
    s.add_argument("--site", required=True, help="exact site name from the sites command")
    add_common(s)
    s.set_defaults(func=cmd_measurements)

    s = sub.add_parser("latest", help="latest observation for one site and measurement")
    s.add_argument("--site", required=True, help="exact site name from the sites command")
    s.add_argument("--measurement", required=True, help="display label or exact 'request as' value from measurements")
    s.add_argument(
        "--exact-request-as",
        action="store_true",
        help="treat --measurement only as a literal RequestAs value, even when it collides with a display label",
    )
    s.add_argument("--window-hours", type=positive_int(720), default=72, help="lookback window in hours (default 72)")
    add_common(s)
    s.set_defaults(func=cmd_latest)

    s = sub.add_parser("rainfall", help="rainfall totals for every gauge over a recent window")
    s.add_argument("--collection", help="read this Hilltop collection instead of the council's usual rainfall one")
    s.add_argument("--hours", type=positive_int(168), default=24, help="totalling window in hours (default 24)")
    s.add_argument("--search", help="case-insensitive site-name filter")
    s.add_argument("--limit", type=positive_int(500), help="maximum gauges to return")
    add_common(s)
    s.set_defaults(func=cmd_rainfall)

    s = sub.add_parser("rivers", help="current river/stream levels with trend over a recent window")
    s.add_argument("--collection", help="read this Hilltop collection instead of the council's usual river ones")
    s.add_argument("--hours", type=positive_int(168), default=24, help="trend window in hours (default 24)")
    s.add_argument("--search", help="case-insensitive site-name filter")
    s.add_argument("--limit", type=positive_int(500), help="maximum sites to return")
    add_common(s)
    s.set_defaults(func=cmd_rivers)

    for kind, text in (("soil", "latest soil moisture at every sensor"), ("groundwater", "latest groundwater level at every bore")):
        s = sub.add_parser(kind, help=text)
        s.add_argument("--search", help="case-insensitive site-name filter")
        s.add_argument("--limit", type=positive_int(500), help="maximum readings to return")
        s.add_argument(
            "--max-age-hours", type=positive_int(24 * 366), default=SNAPSHOT[kind]["max_age"],
            help=f"leave out older readings (default {SNAPSHOT[kind]['max_age']})",
        )
        add_common(s)
        s.set_defaults(func=cmd_snapshot)

    s = sub.add_parser("season", help="rain since a date at one gauge, against the same dates in other years")
    s.add_argument("--site", required=True, help="exact site name from the sites or rainfall command")
    s.add_argument("--from", dest="start", type=iso_date, required=True, help="first day, YYYY-MM-DD")
    s.add_argument("--to", dest="end", type=iso_date, help="last day, YYYY-MM-DD (default yesterday)")
    s.add_argument("--measurement", help="rainfall measurement name (default the council's main one)")
    s.add_argument("--years", type=positive_int(40), default=10, help="how many earlier years to try (default 10)")
    add_common(s)
    s.set_defaults(func=cmd_season)

    s = sub.add_parser("compare", help="one week at one site against the same week in other years")
    s.add_argument("--site", required=True, help="exact site name from the sites command")
    s.add_argument("--measurement", required=True, help="name from the measurements command, e.g. Flow or 'Soil Moisture'")
    s.add_argument("--week-ending", type=iso_date, help="last day of the week, YYYY-MM-DD (default yesterday)")
    s.add_argument("--years", type=positive_int(40), default=10, help="how many earlier years to try (default 10)")
    add_common(s)
    s.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    if getattr(args, "needs_base", True):
        resolve_base(args)
    args.func(args)


if __name__ == "__main__":
    main()
