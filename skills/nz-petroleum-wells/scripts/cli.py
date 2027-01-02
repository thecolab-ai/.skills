#!/usr/bin/env python3
"""Look up New Zealand oil and gas wells (dates, depth, status, result) and petroleum exploration reports."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope  # noqa: E402

PAGE = "https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue"
ROOT = "https://gis.nzpam.govt.nz/server/rest/services/Public/"
HOSTS = {"gis.nzpam.govt.nz"}
PUBLISHER = "New Zealand Petroleum & Minerals (Ministry of Business, Innovation and Employment)"
LICENCE = "Crown copyright; may be reproduced accurately with attribution (https://www.nzpam.govt.nz/about/copyright). Reports may carry others' rights."
WELLS, REPORTS = "GeodataCatalogue_Layers/FeatureServer/4", "GeodataCatalogue_Layers/FeatureServer/5"
WELL_FIELDS = ("Title", "Prospect_Field", "Permit", "Purpose", "Status_Public", "Result_Public", "Total_Depth_Public", "Start_Date", "End_Date",
               "Rig_Release_Date", "Open_File", "Latitude", "Longitude")
REPORT_FIELDS = ("Report_ID", "Title", "Type", "Region", "Permit", "Start_Date", "End_Date", "Open_File")
STATUSES = ("producing", "shut in", "suspended", "plugged", "plugged and abandoned", "injecting", "unknown")
PURPOSES = ("exploration", "appraisal", "production", "injection", "monitor", "disposal")
PLACEHOLDER = "1900-01-01"
STALE_AFTER_DAYS = 400
CAUTIONS = {"wells": "NZP&M's catalogue copy, updated as required, which may be out of date and comes without a guarantee of accuracy. A listed status or "
                     "result is what the catalogue records, not proof of what the well is doing today.",
            "reports": "NZP&M's catalogue copy, updated as required, which may be out of date. The end date is when the work or period covered ended, "
                       "not when the report was written or released."}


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
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < float("inf") else None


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
    command = commands.add_parser("wells", help="oil and gas wells: dates, depth, status and result")
    command.add_argument("--name", "--field", dest="name", help="well or field name, e.g. Mangahewa or Maui-1")
    command.add_argument("--permit", help="permit number, e.g. 38150")
    command.add_argument("--status", help="e.g. producing, suspended, plugged")
    command.add_argument("--result", help="e.g. dry, gas, oil")
    command.add_argument("--purpose", help="e.g. exploration, production")
    command.add_argument("--open", choices=("yes", "no"), help="whether depth, status and result are public")
    command.add_argument("--since", type=a_date, metavar="YYYY-MM-DD", help="drilling started on or after this date")
    command.add_argument("--sort", choices=("newest", "deepest", "name"), default="newest", help="order (default: newest start first)")
    common_arguments(command, 25)
    command = commands.add_parser("reports", help="petroleum reports in the catalogue")
    command.add_argument("--title", help="words in the title, e.g. Mangahewa")
    command.add_argument("--permit", help="permit number, e.g. 38150")
    command.add_argument("--region", help='basin, e.g. "East Coast"')
    command.add_argument("--type", help='e.g. "well report", relinquishment, seismic')
    command.add_argument("--since", type=a_date, metavar="YYYY-MM-DD", help="work ended on or after this date")
    command.add_argument("--limit", type=whole(1, 200), default=25, help="records to return, 1 to 200 (default 25)")
    command.add_argument("--offset", type=whole(0, 100000), default=0, help="records to skip, for the next page")
    command.add_argument("--json", action="store_true")
    return root


def day(value, meta: dict, where: str) -> str | None:
    """The UTC calendar date is the date meant: thousands of records end on 31 December or a month end in UTC, whatever the hour shown."""
    if value is None:
        return None
    try:
        return (datetime(1970, 1, 1) + timedelta(milliseconds=int(value))).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        partial(meta, f"unreadable date in {where}")
        return None


def dates(raw: dict, key: str, meta: dict, **fields) -> dict:
    out = {}
    for name, field in fields.items():
        value = day(raw.get(field), meta, f"{key} {field}")
        out[name] = None if value == PLACEHOLDER else value
        if value == PLACEHOLDER:
            out.setdefault("placeholder_dates", []).append(name)
    return out


def tidy_well(raw: dict, meta: dict) -> dict:
    name = text(raw["Title"])
    depth, open_file = number(raw.get("Total_Depth_Public")), text(raw.get("Open_File"))
    lat, lon = raw.get("Latitude"), raw.get("Longitude")
    located = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon)) and -60 < lat < -25 and -180 <= lon <= 180
    row = {"well": name, "field": text(raw.get("Prospect_Field")), "permit": known(raw.get("Permit")), "purpose": lower(raw.get("Purpose")),
           "details_public": {"yes": True, "no": False}.get(plain(open_file or "")), "status": lower(raw.get("Status_Public")), "result": lower(raw.get("Result_Public")),
           "total_depth_m": depth or None, **dates(raw, name, meta, drilling_started="Start_Date", drilling_ended="End_Date", rig_released="Rig_Release_Date"),
           "latitude": lat if located else None, "longitude": lon if located else None}
    odd = []
    if depth == 0:
        odd.append("depth is recorded as 0, which is not a real depth")
    if row["drilling_started"] and row["drilling_ended"] and row["drilling_ended"] < row["drilling_started"]:
        odd.append("the recorded end is before the start")
    odd += [f"{name.replace('_', ' ')} is in the future" for name in ("drilling_started", "drilling_ended", "rig_released")
            if row[name] and row[name] > nztime.now().date().isoformat()]
    if odd:
        row["check"] = "; ".join(odd)
    return row


def lower(value) -> str | None:
    value = text(value)
    return value.lower() if value else None


def known(value) -> str | None:
    value = text(value)
    return None if value and value.lower() == "unknown" else value


def tidy_report(raw: dict, meta: dict) -> dict:
    key = text(raw["Report_ID"])
    row = {"report_id": key, "title": text(raw.get("Title")), "type": text(raw.get("Type")), "region": text(raw.get("Region")), "permit": known(raw.get("Permit")),
            "open_file": {"yes": True, "no": False}.get(plain(raw.get("Open_File") or "")), **dates(raw, key, meta, started="Start_Date", ended="End_Date")}
    if row["started"] and row["ended"] and row["ended"] < row["started"]:
        row["check"] = "the recorded end is before the start"
    return row


def load(layer: str, fields, key: str, tidy, newest: str) -> tuple[list[dict], dict]:
    meta = provenance(f"{ROOT}{layer}", PUBLISHER, licence=LICENCE)
    meta["source_page"] = PAGE
    rows = [tidy(raw, meta) for raw in read_layer(layer, fields, key, meta)]
    if not rows:
        raise ValueError(f"layer {layer} is empty")
    today = nztime.now().date()
    past = [r[newest] for r in rows if r[newest] and r[newest] <= today.isoformat()]
    meta["latest_data"] = max(past, default=None)
    age = (today - date.fromisoformat(max(past))).days if past else None
    if age is None or age > STALE_AFTER_DAYS:
        meta["warnings"] = [f"STALE: the newest record is dated {meta['latest_data'] or 'unknown'}" + (f", {age} days ago." if age else ".")]
    return rows, meta


def said(query: str, *values) -> bool:
    """Whole words, so that Maui-1 does not find Maui-11."""
    return any(f" {plain(query)} " in f" {plain(v)} " for v in values if v)


def permit_number(value: str) -> str:
    if not re.fullmatch(r"[\w/ -]{1,30}", value) or not re.search(r"\d", value):
        raise InputError(f"{value!r} is not a permit number like 38150")
    return plain(value)


def narrow(rows: list[dict], tests: dict, key: str, meta: dict) -> list[dict]:
    """Rows that pass every test. Those missing a needed detail are counted and named, because they might belong."""
    found, unsure = [], {}
    for row in rows:
        outcome = {name: test(row) for name, test in tests.items()}
        if False in outcome.values():
            continue
        if None not in outcome.values():
            found.append(row)
        for name in (n for n, v in outcome.items() if v is None):
            unsure.setdefault(name, []).append(row[key])
    for name, ids in unsure.items():
        why = f"{plural(len(ids), 'record')} with missing or incomplete {name} could not be checked: {', '.join(ids[:12])}" + (f" and {len(ids) - 12} more" if len(ids) > 12 else "")
        partial(meta, why)
    return found


def filters(args, rows, meta: dict, **choices) -> dict:
    """Tests for the filters that pick from known values."""
    tests = {}
    meta["filters"] = {}
    for name, (field, always) in choices.items():
        if getattr(args, name):
            wanted = matching(getattr(args, name), {r[field] for r in rows} | set(always), name)
            meta["filters"][name] = sorted(wanted)
            tests[name] = lambda r, f=field, w=wanted: None if r[f] is None else r[f] in w
    if args.permit:
        wanted_permit = permit_number(args.permit)
        meta["filters"]["permit"] = args.permit

        def matches_permit(row):
            permits = row["permit"]
            if not permits:
                return None
            if any(plain(p) == wanted_permit for p in re.split(r"[,&]|(?<=\d)\s+(?=\d)", permits)):
                return True
            return None if permits.endswith("...") else False

        tests["permit"] = matches_permit
    return tests


def wells(args) -> tuple[list[dict], dict]:
    check_area(args)
    rows, meta = load(WELLS, WELL_FIELDS, "Title", tidy_well, "drilling_started")
    tests = filters(args, rows, meta, status=("status", STATUSES), result=("result", ()), purpose=("purpose", PURPOSES))
    if args.open:
        tests["public flag"] = lambda r: None if r["details_public"] is None else r["details_public"] == (args.open == "yes")
    if args.since:
        tests["start date"] = lambda r: None if r["drilling_started"] is None else r["drilling_started"] >= args.since
        meta["filters"]["started since"] = args.since
    if args.bbox or args.near:
        inside = {text(raw["Title"]) for raw in read_layer(WELLS, ("Title",), "Title", meta, **area(args))}
        tests["area"] = lambda r: r["well"] in inside
        meta["filters"]["area"] = f"in the box {args.bbox}" if args.bbox else f"within {args.km or 5} km of {args.near[0]},{args.near[1]}"
    if args.name:
        meta["filters"]["name"] = args.name
        tests["name"] = lambda r: said(args.name, r["well"], r["field"])
    found = narrow(rows, tests, "well", meta)
    if args.name and found and not any(plain(r["well"]) == plain(args.name) for r in found):
        permits = {r["permit"] for r in found if r["permit"]}
        names = {r["well"] for r in found}
        others = {}
        for row in rows:
            if row["permit"] in permits and row["well"] not in names and all(test(row) for name, test in tests.items() if name != "name"):
                others[row["permit"]] = others.get(row["permit"], 0) + 1
        if others:
            meta["same_permits"] = (f"Most records have no field name, so wells of this field with other names are not included. {plural(sum(others.values()), 'other well')} "
                                    "on the same permits: " + ", ".join(f"{permit} ({count})" for permit, count in sorted(others.items())) + ". Use --permit to list them.")
    order = {"newest": lambda r: (r["drilling_started"] or "", r["well"]), "deepest": lambda r: (r["total_depth_m"] or 0, r["well"])}
    if args.sort == "name":
        found.sort(key=lambda r: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", " " + plain(r["well"]))])
    else:
        found.sort(key=order[args.sort], reverse=True)
    shown = page(found, args, meta)
    hidden = sum(r["details_public"] is False for r in shown)
    if hidden:
        meta["withheld"] = f"Depth, status and result are not public for {plural(hidden, 'well')} shown. That does not mean dry, zero or still drilling."
    if any((r[k] or "").endswith("-01-01") for r in shown for k in ("drilling_started", "drilling_ended")):
        meta["date_note"] = "Many old wells are dated 1 January, which probably means only the year is known."
    meta["caution"] = CAUTIONS["wells"]
    return shown, meta


def reports(args) -> tuple[list[dict], dict]:
    rows, meta = load(REPORTS, REPORT_FIELDS, "Report_ID", tidy_report, "ended")
    tests = filters(args, rows, meta, region=("region", ()), type=("type", ()))
    if args.since:
        tests["end date"] = lambda r: None if r["ended"] is None else r["ended"] >= args.since
        meta["filters"]["ended since"] = args.since
    if args.title:
        meta["filters"]["title"] = args.title
        tests["title"] = lambda r: None if r["title"] is None else said(args.title, r["title"])
    found = narrow(rows, tests, "report_id", meta)
    found.sort(key=lambda r: (r["ended"] or "", r["report_id"]), reverse=True)
    meta["caution"] = CAUTIONS["reports"]
    return page(found, args, meta), meta


COMMANDS = {"wells": wells, "reports": reports}


def shapes(rows: list[dict], meta: dict) -> list[dict]:
    """GeoJSON points at the published surface position."""
    missing = [r["well"] for r in rows if r["latitude"] is None]
    if missing:
        partial(meta, f"no usable position for {', '.join(missing)}")
    return [{"type": "Feature", "geometry": None if r["latitude"] is None else {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
             "properties": {k: v for k, v in r.items() if k not in ("latitude", "longitude")}} for r in rows]


def show(rows: list[dict], meta: dict) -> None:
    for line in meta.get("warnings", []):
        print(line)
    print(f"{meta['total']} found" + (f", {len(rows)} shown (next page: --offset {meta['next_offset']})" if "next_offset" in meta else ""))
    for row in rows:
        if "report_id" in row:
            print(f"- {row['report_id']} {row['title'] or '(no title)'}\n    {row['type'] or 'type not stated'}; {row['region'] or 'region not stated'}; "
                  f"permit {row['permit'] or 'not stated'}; work ended {row['ended'] or 'not stated'}; "
                  + {True: "open file", False: "not open", None: "open or not: not stated"}[row["open_file"]])
            if "check" in row:
                print(f"    Check: {row['check']}")
            continue
        print(f"- {row['well']}: {row['purpose'] or 'purpose not stated'} well" + (f", {row['field']} field" if row["field"] else "") + f", permit {row['permit'] or 'not stated'}")
        dates_text = f"started {row['drilling_started'] or 'not stated'}, ended {row['drilling_ended'] or 'not stated'}"
        if row["details_public"] is False:
            print(f"    {dates_text}; depth, status and result not public")
        else:
            depth = "not stated" if row["total_depth_m"] is None else f"{row['total_depth_m']:,g} m"
            print(f"    {dates_text}; depth {depth}; status: {row['status'] or 'not stated'}; result: {row['result'] or 'not stated'}")
        if "check" in row:
            print(f"    Check: {row['check']}")
    if meta.get("partial"):
        print("PARTIAL: " + "; ".join(meta["not_available"]))
    for key in ("withheld", "same_permits", "date_note"):
        if key in meta:
            print(meta[key])
    print(f"\n{meta['caution']}\nSource: {PUBLISHER}, {meta['source_page']}\nLayer: {meta['source_url']}\n"
          f"Newest record {meta['latest_data']}; retrieved {meta['retrieved_at']}\n{LICENCE}")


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
        print(f"nz-petroleum-wells: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
