#!/usr/bin/env python3
"""Find New Zealand mining, oil and gas permits, permit applications and recently relinquished land."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urlencode
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope  # noqa: E402

PAGE = "https://www.nzpam.govt.nz/maps-geoscience/minerals-webmaps"
LAND_PAGE = "https://www.nzpam.govt.nz/permits/minerals/land-available"
ROOT = "https://gis.nzpam.govt.nz/server/rest/services/Public/"
HOSTS = {"gis.nzpam.govt.nz", "www.nzpam.govt.nz"}
PUBLISHER = "New Zealand Petroleum & Minerals (Ministry of Business, Innovation and Employment)"
LICENCE = "Crown copyright; may be reproduced accurately with attribution (https://www.nzpam.govt.nz/about/copyright)"
LAYERS = {("permits", "minerals"): "Permits_Minerals_Layers/FeatureServer/1", ("applications", "minerals"): "Permits_Minerals_Layers/FeatureServer/0",
          ("permits", "petroleum"): "Permits_Petroleum_Layers/FeatureServer/1", ("applications", "petroleum"): "Permits_Petroleum_Layers/FeatureServer/2"}
KEYS = {"permits": "Permit_Number", "applications": "Application_ID"}
SHARED = ("Permit_Number", "Permit_Type_Code", "Operation_Name", "Minerals", "Permit_Location", "Permit_Offshore_Onshore", "Permit_Area",
          "Permit_Area_Unit", "Permit_Duration_in_Years", "Permit_Duration_in_Months", "Subsequent_to_Permit")
FIELDS = {"permits": (*SHARED, "Permit_Status", "Permit_Status_Date", "Permit_Grant_Date", "Permit_Expiry_Date"),
          "applications": ("Application_ID", *SHARED, "Change_Type", "Change_Status", "Change_Status_Date", "Received_Date")}
# Values that exist even when no record has them today, so that asking for one is a true "none" and not an error.
STATUSES = {"permits": ("Active", "Active - Change Pending", "Extension Pending", "Subsequent Permit Pending", "Land Decision Pending"),
            "applications": ("Accepted", "Under Evaluation", "In Recommendation", "Awaiting Approval", "FTA - Accepted")}
TYPES = ("Prospecting Permit", "Exploration Permit", "Mining Permit", "Mining Licence", "Coal Mining Licence", "Ancillary Coal Mining Licence",
         "Special Purpose Mining Permit", "Gold Fossicking Area")
REGIONS = tuple(f"{name} Region" for name in (
    "Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne", "Hawke's Bay", "Taranaki", "Manawatu-Whanganui", "Wellington", "Tasman",
    "Nelson", "Marlborough", "West Coast", "Canterbury", "Otago", "Southland")) + ("Taranaki Basin", "Canterbury Basin")
UNITS = {"ha": "ha", "sqkm": "km2"}
PETROLEUM = ("gas", "oil", "condensate", "lpg", "petroleum")
STALE_AFTER_DAYS = 45
CAUTION = ("NZP&M's map copy of the permit register, which may be out of date. It lists current permits and applications for new permits, "
           "not expired, surrendered or declined ones, nor applications to change a permit. A permit alone does not show that mining is happening, "
           "or that anyone may enter the land.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", str(text).casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("'", "").replace("’", "")))


def number(value):
    """A published number, or None when the source has nothing usable there. Never turns a gap into 0."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and value >= 0 else None


def pick(query: str, names, what: str) -> str:
    """The one name meant by `query`: an exact name first, then the only name holding all its words."""
    names, wanted = list(names), plain(query)
    found = [n for n in names if plain(n) == wanted] or [
        n for n in names if wanted and all(word in plain(n).split() for word in wanted.split())]
    if len(found) != 1:
        problem = f"{query!r} matches several {what}" if found else f"no {what} matches {query!r}"
        raise InputError(f"{problem}; choose from: {'; '.join(found or names)}")
    return found[0]


def good_rows(rows, key: str, meta: dict, where: str) -> list[dict]:
    """Rows that can be used. An odd one is counted and named in meta, and the rest still answer."""
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{where} is no longer a list of rows")
    good = [r for r in rows if isinstance(r, dict) and isinstance(r.get(key), str) and r[key].strip()]
    if not good:
        raise ValueError(f"no row of {where} has a {key}")
    if len(good) != len(rows):
        partial(meta, f"{len(rows) - len(good)} unreadable row(s) skipped in {where}")
    return good


def partial(meta: dict, why: str) -> None:
    meta["partial"] = True
    if why not in meta.setdefault("not_available", []):
        meta["not_available"].append(why)


def section(data, *path):
    """Step into nested data; a missing level means the file changed."""
    for step in path:
        if not isinstance(data, dict) or not isinstance(data.get(step), (dict, list)) or not data[step]:
            raise ValueError(f"the source file no longer has {' > '.join(map(str, path))}")
        data = data[step]
    return data


def plural(count: int, thing: str) -> str:
    return f"{count} {thing}" + ("" if count == 1 else "s")


def whole(low: int, high: int):
    def read(value: str) -> int:
        if not re.fullmatch(r"\d{1,6}", value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError(f"{value!r} is not a whole number from {low} to {high}")
        return int(value)
    return read


def a_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat() if re.fullmatch(r"\d{4}-\d\d-\d\d", value) else date.fromisoformat("bad").isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date like 2026-12-31") from None


def a_place(value: str) -> tuple[float, float]:
    try:
        lat, lon = (float(part) for part in value.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not latitude,longitude such as -37.39,175.84") from None
    if not (-60 <= lat <= -25 and (155 <= lon <= 180 or -180 <= lon <= -170)):
        raise argparse.ArgumentTypeError(f"{value!r} is not in New Zealand or its waters: give latitude first, e.g. -37.39,175.84")
    return lat, lon


class PlaceParser(Parser):
    """Lets a value that starts with a minus sign follow --near or --bbox after a space."""

    def parse_args(self, args=None, namespace=None):
        joined = []
        for arg in args or []:
            if joined and joined[-1] in ("--near", "--bbox") and re.match(r"-\d", arg):
                joined[-1] += "=" + arg
            else:
                joined.append(arg)
        return super().parse_args(joined, namespace)


def common_arguments(command, limit: int) -> None:
    add_spatial_arguments(command)
    command.add_argument("--near", type=a_place, metavar="LAT,LON", help="within --km of a point, e.g. -37.39,175.84")
    command.add_argument("--km", type=whole(1, 200), help="distance for --near in kilometres (default 5)")
    command.add_argument("--limit", type=whole(1, 200), default=limit, help=f"records to return, 1 to 200 (default {limit})")
    command.add_argument("--offset", type=whole(0, 100000), default=0, help="records to skip, for the next page")
    command.add_argument("--json", action="store_true")


def check_area(args) -> None:
    if args.near and args.bbox:
        raise InputError("use --near or --bbox, not both")
    if args.km and not args.near:
        raise InputError("--km goes with --near LAT,LON")


def ask(layer: str, **params) -> dict:
    """One ArcGIS query. The service reports its own failures inside an HTTP 200 reply."""
    url = f"{ROOT}{layer}/query?" + urlencode({"where": "1=1", "f": "json", **params})
    reply = nzfetch.fetch_json(url, timeout=30, max_bytes=30_000_000, allowed_hosts=HOSTS)
    if not isinstance(reply, dict):
        raise ValueError(f"layer {layer} did not return an object")
    if "error" in reply:
        problem = reply["error"] if isinstance(reply["error"], dict) else {}
        text = f"the map service refused the query on {layer}: {problem.get('message')} (code {problem.get('code')})"
        if problem.get("code") in (401, 403, 498, 499):
            raise nzfetch.Blocked(text)
        if problem.get("code") == 429:
            raise nzfetch.RateLimited(text)
        raise nzfetch.FetchError(text) if problem.get("code") in (500, 502, 503, 504) else ValueError(text)
    if not isinstance(reply.get("features"), list):
        raise ValueError(f"layer {layer} returned no list of features")
    return reply


def read_layer(layer: str, fields, key: str, meta: dict, **params) -> list[dict]:
    """Every matching record, page by page. Repeated or nameless records are counted, not answered with."""
    records, seen, offset, odd = [], set(), 0, 0
    for _ in range(20):
        reply = ask(layer, outFields=",".join(fields), returnGeometry="false", orderByFields="OBJECTID", resultOffset=offset, resultRecordCount=2000, **params)
        for feature in reply["features"]:
            row = feature.get("attributes") if isinstance(feature, dict) else None
            if not isinstance(row, dict) or not isinstance(row.get(key), str) or not row[key].strip():
                odd += 1
            elif row[key] not in seen:
                seen.add(row[key])
                records.append(row)
            else:
                partial(meta, f"repeated {key} in {layer}, only the first entry retained")
        offset += len(reply["features"])
        if not reply.get("exceededTransferLimit"):
            break
        if not reply["features"]:
            raise ValueError(f"layer {layer} says it has more records but returned none")
    else:
        raise ValueError(f"layer {layer} has more records than this tool reads")
    if records:
        missing = [field for field in fields if not any(field in row for row in records)]
        if missing:
            raise ValueError(f"layer {layer} no longer has " + ", ".join(missing))
        if any(field not in row for row in records for field in fields):
            partial(meta, f"some records in {layer} have missing fields")
    if odd and not records:
        raise ValueError(f"no record of layer {layer} has a {key}")
    if odd:
        partial(meta, f"{plural(odd, 'record')} without a {key} skipped")
    return records


def area(args) -> dict:
    """The map filter the service applies: whatever touches the box or circle."""
    if args.bbox:
        return {"geometry": ",".join(map(str, args.bbox)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}
    if args.near:
        return {"geometry": f"{args.near[1]},{args.near[0]}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                "distance": args.km or 5, "units": "esriSRUnit_Kilometer"}
    return {}


def text(value) -> str | None:
    return " ".join(value.split()) or None if isinstance(value, str) else None


def matching(query: str, known, what: str) -> set[str]:
    """Every known value containing the words asked for; an unknown one is an error that lists the choices."""
    known = sorted({k for k in known if k})
    found = {k for k in known if plain(query) and plain(query) in plain(k)}
    if not found:
        raise InputError(f"no {what} matches {query!r}; choose from: {'; '.join(known)}")
    return found


def page(rows: list, args, meta: dict) -> list:
    meta["total"] = len(rows)
    if args.offset and args.offset >= len(rows):
        raise InputError(f"--offset {args.offset} is past the last of {plural(len(rows), 'matching record')}")
    shown = rows[args.offset:args.offset + args.limit]
    if args.offset + len(shown) < len(rows):
        meta["next_offset"] = args.offset + len(shown)
    return shown


def build_parser() -> argparse.ArgumentParser:
    root = PlaceParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name, about in (("permits", "current permits, licences and gold fossicking areas"), ("applications", "applications for new permits being considered")):
        command = commands.add_parser(name, help=about)
        command.add_argument("--commodity", choices=("all", "minerals", "petroleum"), default="all", help="petroleum covers oil and gas (default: all)")
        command.add_argument("--region", help='region or petroleum basin, e.g. "West Coast" or Taranaki')
        command.add_argument("--mineral", help="e.g. gold, coal, ironsand, gas")
        command.add_argument("--type", help="prospecting, exploration, mining, licence or fossicking")
        command.add_argument("--status", help='e.g. "extension pending"' if name == "permits" else 'e.g. "under evaluation"')
        command.add_argument("--name", help="words in the operation name, e.g. Stockton")
        command.add_argument("--since", type=a_date, metavar="YYYY-MM-DD", help="status date on or after this date")
        if name == "permits":
            command.add_argument("--expires-by", type=a_date, metavar="YYYY-MM-DD", help="expiry date on or before this date, soonest first")
        common_arguments(command, 25)
    command = commands.add_parser("lookup", help="one permit or application by its number")
    command.add_argument("number", help="e.g. 41808 or 61234.01")
    command.add_argument("--format", choices=("json", "geojson"), default="json", help="geojson adds the permit's outline")
    command.add_argument("--json", action="store_true")
    command = commands.add_parser("relinquished", help="land given up or expired in the latest decision round, and open contests for it")
    command.add_argument("--json", action="store_true")
    return root


def day(value, meta: dict, where: str) -> str | None:
    """Dates are midnight UTC of the calendar date itself, so no time zone shift applies."""
    if value is None:
        return None
    try:
        return (datetime(1970, 1, 1) + timedelta(milliseconds=int(value))).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        partial(meta, f"unreadable date in {where}")
        return None


def minerals(value) -> list[str]:
    return list(dict.fromkeys(m for m in (text(part) for part in (value or "").split(",")) if m))


def tidy(kind: str, commodity: str, raw: dict, meta: dict) -> dict:
    key = raw[KEYS[kind]].strip()
    when = lambda field: day(raw.get(field), meta, f"{key} {field}")  # noqa: E731
    size = str(raw.get("Permit_Area") or "").strip()
    unit = text(raw.get("Permit_Area_Unit"))
    years, months = raw.get("Permit_Duration_in_Years"), raw.get("Permit_Duration_in_Months")
    previous = text(raw.get("Subsequent_to_Permit"))
    if raw.get("Minerals") is not None and not isinstance(raw["Minerals"], str):
        partial(meta, f"{key}: unreadable Minerals")
    row = {"record": "current permit" if kind == "permits" else "application", "permit_number": text(raw.get("Permit_Number"))}
    if kind == "applications":
        row.update(application_id=key, application_type=text(raw.get("Change_Type")))
    row.update(commodity=commodity, type=text(raw.get("Permit_Type_Code")), operation_name=text(raw.get("Operation_Name")),
               minerals=minerals(text(raw.get("Minerals"))), region=text(raw.get("Permit_Location")), onshore_offshore=text(raw.get("Permit_Offshore_Onshore")),
               area=float(size) if re.fullmatch(r"\d+(\.\d+)?", size) else None, area_unit=UNITS.get(plain(unit or ""), unit),
               duration=", ".join(plural(n, w) for n, w in ((years, "year"), (months, "month")) if isinstance(n, int) and n > 0) or None,
               follows_permit=None if previous == "N/A" else previous)
    if kind == "applications":
        return {**row, "status": text(raw.get("Change_Status")), "status_date": when("Change_Status_Date"), "received": when("Received_Date")}
    row.update(status=text(raw.get("Permit_Status")), status_date=when("Permit_Status_Date"), granted=when("Permit_Grant_Date"), expires=when("Permit_Expiry_Date"))
    row["expiry_date_passed"] = row["expires"] < nztime.now().date().isoformat() if row["expires"] else None
    return row


def register(kinds, commodities) -> tuple[list[dict], dict]:
    chosen = [(k, c) for k in kinds for c in commodities]
    meta = provenance(f"{ROOT}{LAYERS[chosen[0]]}", PUBLISHER, licence=LICENCE)
    meta["source_layers"] = [f"{ROOT}{LAYERS[pair]}" for pair in chosen]
    meta["source_page"] = PAGE
    rows = []
    for kind, commodity in chosen:
        found = [tidy(kind, commodity, raw, meta) for raw in read_layer(LAYERS[kind, commodity], FIELDS[kind], KEYS[kind], meta)]
        if not found and (kind, commodity) != ("applications", "petroleum"):  # there may truly be no oil and gas applications
            raise ValueError(f"the {commodity} {kind} layer is empty")
        newest = max((r["status_date"] for r in found if r["status_date"]), default=None)
        if commodity == "minerals":  # something changes most weeks here; petroleum can be quiet for months
            age = (nztime.now().date() - date.fromisoformat(newest)).days if newest else None
            if age is None or age > STALE_AFTER_DAYS:
                meta.setdefault("warnings", []).append(f"STALE: the newest change in the minerals {kind} is dated {newest or 'unknown'}"
                                                       + (f", {age} days ago." if age else "."))
        rows += found
    meta["latest_data"] = max((r["status_date"] for r in rows if r["status_date"]), default=None)
    meta["caution"] = CAUTION
    return rows, meta


def identity(row: dict) -> str:
    return row.get("application_id") or row["permit_number"]


def search(args) -> tuple[list[dict], dict]:
    check_area(args)
    kind = args.command
    commodities = ("minerals", "petroleum") if args.commodity == "all" else (args.commodity,)
    rows, meta = register((kind,), commodities)
    filters, tests = {}, {}
    known = {"region": {r["region"] for r in rows} | set(REGIONS), "type": {r["type"] for r in rows} | set(TYPES),
             "status": {r["status"] for r in rows} | set(STATUSES[kind])}
    for field, values in known.items():
        if getattr(args, field):
            wanted = matching(getattr(args, field), values, field)
            filters[field] = sorted(wanted)
            tests[field] = lambda r, f=field, w=wanted: None if r[f] is None else r[f] in w
    mineral = None
    if args.mineral:
        names = {m for r in rows for m in r["minerals"]}
        wanted = plain(args.mineral)
        mineral = {m for m in names if plain(m) == wanted or
                   (wanted == "coal" and m.casefold().startswith("coal - "))}
        mineral = mineral or matching(args.mineral, names, "mineral")
        filters["mineral"] = sorted(mineral)
        fuel = "petroleum" if any(word in PETROLEUM for word in plain(args.mineral).split()) else "minerals"
        tests["mineral"] = lambda r: bool(mineral & set(r["minerals"])) if r["minerals"] or r["commodity"] != fuel else None
    if args.since:
        filters["status date from"] = args.since
        tests["status date"] = lambda r: None if r["status_date"] is None else r["status_date"] >= args.since
    if getattr(args, "expires_by", None):
        filters["expires by"] = args.expires_by
        tests["expiry date"] = lambda r: None if r["expires"] is None else r["expires"] <= args.expires_by
    if args.name:
        if not plain(args.name):
            raise InputError("give words in an operation name")
        filters["name"] = args.name
        tests["operation name"] = lambda r: None if r["operation_name"] is None else plain(args.name) in plain(r["operation_name"])
    if args.bbox or args.near:
        inside = {raw[KEYS[kind]].strip() for c in commodities for raw in read_layer(LAYERS[kind, c], (KEYS[kind],), KEYS[kind], meta, **area(args))}
        strangers = inside - {identity(r) for r in rows}
        if strangers:
            partial(meta, "in this area but missing from the register reply: " + ", ".join(sorted(strangers)))
        tests["area"] = lambda r: identity(r) in inside
        filters["area"] = f"touches the box {args.bbox}" if args.bbox else f"within {args.km or 5} km of {args.near[0]},{args.near[1]}"
    found, unsure, broad = [], {}, []
    for row in rows:
        outcome = {name: test(row) for name, test in tests.items()}
        others = {v for name, v in outcome.items() if name != "mineral"}
        if mineral and outcome["mineral"] is False and others <= {True} and row["commodity"] == fuel and covers_a_group(row):
            broad.append(identity(row))
        if False in outcome.values():
            continue
        if None in outcome.values():
            for name in (n for n, v in outcome.items() if v is None):
                unsure.setdefault(name, []).append(identity(row))
        else:
            found.append(row)
    for name, ids in unsure.items():
        why = f"{plural(len(ids), 'record')} with no {name} recorded could not be checked: {listed(ids)}"
        if name == "operation name":
            meta["unnamed"] = why
        else:
            partial(meta, why)
    if broad:
        meta["broad_permits"] = f"Not counted above: {plural(len(broad), 'record')} for a whole group of minerals, which may include {args.mineral}: {listed(broad)}"
    if getattr(args, "expires_by", None):
        found.sort(key=lambda r: (r["expires"], identity(r)))
    else:
        found.sort(key=lambda r: (r["status_date"] or "", identity(r)), reverse=True)
    meta["filters"] = filters
    meta["by_status"] = dict(Counter(r["status"] or "not stated" for r in found).most_common())
    return page(found, args, meta), meta


def covers_a_group(row: dict) -> bool:
    """Some permits name "All metallic minerals" or "Conventional Petroleum" in place of each mineral."""
    return any(plain(m).startswith(("all ", "conventional petroleum")) or plain(m) == "petroleum" for m in row["minerals"])


def listed(ids: list[str]) -> str:
    return ", ".join(ids[:20]) + (f" and {len(ids) - 20} more" if len(ids) > 20 else "")


def lookup(args) -> tuple[list[dict], dict]:
    wanted = args.number.strip()
    if not re.fullmatch(r"\d{4,9}(\.\d{1,3})?", wanted):
        raise InputError(f"{args.number!r} is not a permit or application number like 41808 or 61234.01")
    rows, meta = register(("permits", "applications"), ("minerals", "petroleum"))
    found = []
    for row in rows:
        if wanted in (row["permit_number"], row.get("application_id")):
            found.append({"matched_on": "number", **row})
        elif wanted == row["follows_permit"]:
            found.append({"matched_on": "follows_permit", **row})
    meta["total"] = len(found)
    if not found and meta.get("partial"):
        meta["note"] = f"{wanted} was not found in the records that could be checked. The search was incomplete."
    elif not found:
        meta["note"] = (f"{wanted} is not a current permit or an application for a new one. It may have expired, been surrendered or declined, "
                        "or be mistyped. NZP&M's online permitting system holds old permits.")
    return sorted(found, key=lambda r: r["matched_on"] != "number"), meta


class Tables(HTMLParser):
    """The page's tables as lists of rows, and its text."""

    def __init__(self):
        super().__init__()
        self.tables, self.words, self.cell = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.tables[-1]:
            self.tables[-1][-1].append(" ".join("".join(self.cell).split()))
            self.cell = None

    def handle_data(self, data):
        self.words.append(data)
        if self.cell is not None:
            self.cell.append(data)


def slash_day(value: str) -> str | None:
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def long_day(pattern: str, words: str) -> str | None:
    match = re.search(pattern + r"\s+(?:[A-Z][a-z]+day\s+)?(\d{1,2} [A-Z][a-z]+ \d{4})", words)
    try:
        return datetime.strptime(match[1], "%d %B %Y").date().isoformat() if match else None
    except ValueError:
        return None


def relinquished(args) -> tuple[list[dict], dict]:
    meta = provenance(LAND_PAGE, PUBLISHER, licence=LICENCE)
    parser = Tables()
    body = nzfetch.fetch_bytes(LAND_PAGE, timeout=30, max_bytes=3_000_000, allowed_hosts=HOSTS)[0]
    if body.lower().count(b"</table>") != len(re.findall(rb"<table\b", body, re.I)):
        raise ValueError("incomplete land decision tables")
    parser.feed(body.decode("utf-8", "replace"))
    words = " ".join(" ".join(parser.words).split())
    decided = long_day("Land status decisions made on", words)
    if not decided:
        raise ValueError("the page no longer states the date of its land status decisions")
    out, seen = [], set()
    for table in parser.tables:
        heads = [plain(h) for h in table[0]] if table else []
        kind = "land decision" if "relinquish date" in heads else "contest round" if "close date" in heads else None
        if not kind:
            continue
        if kind == "land decision" and "permit id" not in heads:
            raise ValueError("land decisions have no permit ID column")
        seen.add(kind)
        for cells in table[1:]:
            if len(cells) != len(heads) or not any(cells):
                partial(meta, f"unreadable row skipped in the {kind} table: {' | '.join(cells)[:80]}")
                continue
            if plain(cells[0]) in ("none", "nil"):
                continue
            cell = dict(zip(heads, cells))
            get = lambda name: cell.get(name) or None  # noqa: E731
            if kind == "land decision":
                row = {"record": kind, "permit_number": get("permit id"), "type": get("permit type"), "reason": get("relinquish reason"),
                       "relinquished": slash_day(cell["relinquish date"]), "decision_date": decided, "minerals": minerals(cell.get("minerals")),
                       "region": get("location region"), "area": get("area")}
            else:
                row = {"record": kind, "contest_id": cells[0], "permit_number": get("prior permit id"), "mineral_group": get("mineral group"),
                       "region": get("region"), "area": get("land area"), "opens": slash_day(cell.get("open date", "")), "closes": slash_day(cell["close date"]),
                       "dates_as_published": f"{cell.get('open date')} to {cell['close date']}"}
            if kind == "land decision" and not row["relinquished"]:
                partial(meta, f"{row['permit_number']}: unreadable date {cell['relinquish date']!r}")
            out.append(row)
    if seen != {"land decision", "contest round"}:
        raise ValueError("the page no longer has its land decision and contest round tables")
    upcoming = long_day("next round of land status decisions will be made on", words)
    meta.update(latest_data=decided, next_round=upcoming, page_updated=long_day("Last updated:", words), total=len(out))
    age = (nztime.now().date() - date.fromisoformat(decided)).days
    if age > 60 or (upcoming and upcoming < (nztime.now().date() - timedelta(days=14)).isoformat()):
        meta["warnings"] = [f"STALE: the latest decisions are dated {decided}, {age} days ago."]
    meta["caution"] = ("Only the latest round is listed. It shows permits that ended, not land that is free now: NZP&M says to check the area against "
                       "its permit webmap. Minerals only, not oil and gas.")
    return out, meta


COMMANDS = {"permits": search, "applications": search, "lookup": lookup, "relinquished": relinquished}


def shapes(rows: list[dict], meta: dict) -> list[dict]:
    """GeoJSON features with the outlines of the rows returned, in WGS84."""
    outlines = {}
    for kind, record in (("permits", "current permit"), ("applications", "application")):
        for commodity in ("minerals", "petroleum"):
            ids = [identity(r) for r in rows if r["record"] == record and r["commodity"] == commodity]
            for start in range(0, len(ids), 40):
                quoted = ",".join("'" + i.replace("'", "''") + "'" for i in ids[start:start + 40])
                reply = ask(LAYERS[kind, commodity], where=f"{KEYS[kind]} IN ({quoted})", outFields=KEYS[kind], returnGeometry="true", outSR=4326,
                            geometryPrecision=6, f="geojson")
                for feature in reply["features"]:
                    shape = feature.get("geometry")
                    if isinstance(shape, dict) and shape.get("coordinates"):
                        outlines[record, feature["properties"][KEYS[kind]].strip()] = shape
    missing = [identity(r) for r in rows if (r["record"], identity(r)) not in outlines]
    if missing:
        partial(meta, f"no outline returned for {listed(missing)}")
    return [{"type": "Feature", "geometry": outlines.get((r["record"], identity(r))), "properties": r} for r in rows]


def show(rows: list[dict], meta: dict) -> None:
    for line in meta.get("warnings", []):
        print(line)
    print(f"{meta['total']} found" + (f", {len(rows)} shown (next page: --offset {meta['next_offset']})" if "next_offset" in meta else ""))
    for row in rows:
        size = row["area"] if isinstance(row["area"], str) else "area not stated" if row["area"] is None else f"{row['area']:g} {row['area_unit'] or ''}"
        if row["record"] == "land decision":
            print(f"- {row['permit_number']} {row['type']}, {', '.join(row['minerals'])}, {row['region']}, {size}: {row['reason']}, {row['relinquished'] or 'date unreadable'}")
            continue
        if row["record"] == "contest round":
            print(f"- Contest {row['contest_id']} for land from {row['permit_number']}, {row['region']}, {size}: {row['dates_as_published']}")
            continue
        what = ", ".join(row["minerals"][:5]) + (f" and {len(row['minerals']) - 5} more" if len(row["minerals"]) > 5 else "") or "minerals not stated"
        name = f"{row.get('application_id') or row['permit_number']} {row['operation_name'] or '(no operation name)'}"
        print(f"- {name}: {row['type']}" + (" application" if "application_id" in row else "") + f", {what}; {row['region'] or 'region not stated'}, {size}")
        dates = f"received {row['received'] or 'not stated'}" if "application_id" in row else (
            f"granted {row['granted'] or 'not stated'}, expires {row['expires'] or 'not stated'}" + (" (date has passed)" if row["expiry_date_passed"] else ""))
        print(f"    {row['status'] or 'Status not stated'} (status date {row['status_date'] or 'not stated'}); {dates}" + (f"; follows permit {row['follows_permit']}" if row["follows_permit"] else ""))
    if meta.get("partial"):
        print("PARTIAL: " + "; ".join(meta["not_available"]))
    for key in ("note", "broad_permits", "unnamed"):
        if key in meta:
            print(meta[key])
    if meta.get("next_round"):
        print(f"Decisions made {meta['latest_data']}; next round {meta['next_round']}")
    print(f"\n{meta['caution']}\nSource: {PUBLISHER}, {meta.get('source_page', meta['source_url'])}\nLayers: {', '.join(meta.get('source_layers', [meta['source_url']]))}\n"
          f"Newest change {meta['latest_data']}; retrieved {meta['retrieved_at']}\n{LICENCE}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(a.split("=")[0] == "--format" for a in argv)
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        if any(isinstance(value, str) and not value.strip() for value in vars(args).values()):
            raise InputError("an argument was given an empty value: give a value or leave it out")
        rows, meta = COMMANDS[args.command](args)
        meta["returned"] = len(rows)
        if getattr(args, "format", "json") == "geojson":
            print(json.dumps(geojson_envelope(shapes(rows, meta), meta), ensure_ascii=False))
        elif machine:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(rows, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, f"source schema changed: {exc}"
    except nzfetch.FetchError as exc:
        code, message = (6, f"source schema changed: {exc}") if exc.status in (404, 410) else (5, f"network error: {exc}")
        retry_after = exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"source schema changed: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(PAGE, PUBLISHER, licence=LICENCE), retry_after=retry_after),
                         indent=2, ensure_ascii=False))
    else:
        print(f"nz-mining-permits: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
