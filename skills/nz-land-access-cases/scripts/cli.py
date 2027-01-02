#!/usr/bin/env python3
"""Find Outdoor Access Commission cases on overseas investment access, road stopping and tenure review."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Herenga ā Nuku Aotearoa, the Outdoor Access Commission"
HOST = "maps.herengaanuku.govt.nz"
SERVICE = f"https://{HOST}/maps/rest/services/Herenga_a_Nuku_Cases/MapServer"
KINDS = {"oio": (3, "OIO implementation"), "road-stopping": (4, "Road stopping enquiry"), "tenure-review": (5, "Tenure review")}
FIELDS = "OBJECTID,ID,Case_Name,Case_Type,Land_type,Access_Use,Destination,Case_Status,Date__Opened,Date__Closed,Dataset__Updated"
PAGE = 2000
MAX_PAGES = 5


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    data = nzfetch.fetch_json(url, timeout=30, allowed_hosts={HOST}, max_bytes=8_000_000)
    return data[0] if isinstance(data, tuple) else data


def query_url(layer, offset=0):
    return f"{SERVICE}/{layer}/query?" + urlencode({
        "where": "1=1", "outFields": FIELDS, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 3,
        "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})


def day(value):
    """Dates are held as midnight UTC, so the UTC date is the date as entered."""
    if value is None:
        return None
    if type(value) is not int:
        raise ValueError("date is not a number")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).date().isoformat()


def parts(value):
    return [p.strip() for p in (value or "").split("|") if p.strip()]


def record(raw, kind):
    a, point = raw["attributes"], raw["geometry"]
    if type(a["ID"]) is not int or a["Case_Type"] != KINDS[kind][1] or not isinstance(a["Case_Status"], str):
        raise ValueError("case fields missing or of another kind")
    opened, closed = day(a["Date__Opened"]), day(a.get("Date__Closed"))
    if opened is None:
        raise ValueError("no opening date")
    lon, lat = float(point["x"]), float(point["y"])
    if not (-90 <= lat <= -30 and 160 <= abs(lon) <= 180):
        raise ValueError("point is outside New Zealand")
    name = a.get("Case_Name") or ""
    note = None
    if closed and closed < opened:
        note = "The source has a closing date before the opening date."
    elif not closed and a["Case_Status"] == "Closed":
        note = "Closed, with no closing date published."
    return {
        "case_id": a["ID"],
        "kind": kind,
        "case_type": a["Case_Type"],
        # Other case names can hold applicants, and road stopping names are withheld by the source.
        "tenure_review_name": name.strip() or None if kind == "tenure-review" else None,
        "oio_consent_numbers": sorted(set(re.findall(r"\b20\d{7}\b", name))) if kind == "oio" else [],
        "case_status": a["Case_Status"],
        "opened": opened,
        "closed": closed,
        "land_types": parts(a.get("Land_type")),
        "destinations": parts(a.get("Destination")),
        "access_uses": parts(a.get("Access_Use")),
        "approx_lat": round(lat, 3),
        "approx_lon": round(lon, 3),
        "note": note,
    }, day(a.get("Dataset__Updated"))


def read_kind(kind):
    layer, rows, skipped, updated, seen = KINDS[kind][0], [], [], set(), set()
    more, offset = True, 0
    for page_no in range(MAX_PAGES):
        if page_no:
            time.sleep(0.3)
        data = fetch(query_url(layer, offset))
        if isinstance(data, dict) and "error" in data:
            problem = data["error"] if isinstance(data["error"], dict) else {}
            raise nzfetch.FetchError(f"the map service refused the query: {problem.get('code')} {problem.get('message')}")
        page = data.get("features") if isinstance(data, dict) else None
        if not isinstance(page, list):
            raise ValueError("feature list missing")
        for raw in page:
            try:
                if raw["attributes"]["OBJECTID"] in seen:
                    continue
                seen.add(raw["attributes"]["OBJECTID"])
                row, stamp = record(raw, kind)
                rows.append(row)
                updated.add(stamp)
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
                a = raw.get("attributes") if isinstance(raw, dict) else None
                skipped.append({"kind": kind, "case_id": a.get("ID") if isinstance(a, dict) else None, "reason": str(exc)})
        offset += len(page)
        more = data.get("exceededTransferLimit") is True or len(page) >= PAGE
        if not more or not page:
            break
    if not rows and not skipped and not more:
        count = fetch(f"{SERVICE}/{layer}/query?where=1%3D1&returnCountOnly=true&f=json")
        if isinstance(count, dict) and "error" not in count and type(count.get("count")) is int and count["count"] == 0:
            return [], [], set(), False
    if not rows:
        raise ValueError(f"no readable {KINDS[kind][1]} cases ({len(skipped)} unreadable), where the service has always had some")
    return rows, skipped, updated - {None}, more


def distance_km(lat1, lon1, lat2, lon2):
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def cases(args):
    if args.radius_km is not None and not args.near:
        raise InputError("--radius-km needs --near LAT,LON")
    if args.near and args.bbox:
        raise InputError("Use --near or --bbox, not both")
    if args.opened_from and args.opened_to and args.opened_from > args.opened_to:
        raise InputError("--opened-from is after --opened-to")
    kinds = [args.kind] if args.kind else list(KINDS)
    rows, skipped, updated, unread = [], [], set(), False
    for n, kind in enumerate(kinds):
        if n:
            time.sleep(0.3)
        got, bad, stamps, more = read_kind(kind)
        rows, skipped, updated, unread = rows + got, skipped + bad, updated | stamps, unread or more
    found = rows
    if args.oio_consent:
        found = [r for r in found if args.oio_consent in r["oio_consent_numbers"]]
    if args.case_status:
        found = [r for r in found if r["case_status"].casefold() == args.case_status]
    if args.opened_from:
        found = [r for r in found if r["opened"] >= args.opened_from]
    if args.opened_to:
        found = [r for r in found if r["opened"] <= args.opened_to]
    if args.bbox:
        west, south, east, north = args.bbox
        found = [r for r in found if west <= r["approx_lon"] <= east and south <= r["approx_lat"] <= north]
    if args.near:
        radius = args.radius_km or 25
        for row in found:
            row["distance_km"] = distance_km(*args.near, row["approx_lat"], row["approx_lon"])
        found = sorted((r for r in found if r["distance_km"] <= radius), key=lambda r: r["distance_km"])
        for row in found:
            row["distance_km"] = round(row["distance_km"], 1)
    else:
        found = sorted(found, key=lambda r: (r["opened"], r["case_id"]), reverse=True)
    shown = found[:args.limit]
    layers = [KINDS[k][0] for k in kinds]
    meta = provenance(query_url(layers[0]), OWNER, licence="CC BY 4.0", latest_data=min(updated) if updated else None)
    meta |= {
        "source_urls": [query_url(layer) for layer in layers], "attribution": "Outdoor Access Commission",
        "kinds": kinds, "searched": len(rows), "matched": len(found), "returned": len(shown), "skipped": skipped, "more_not_read": unread,
        "partial": bool(skipped or unread or len(shown) < len(found)),
        "notice": ((f"Commission snapshot dated {min(updated)}. " if updated else "Undated Commission snapshot. ")
                   + "This is not live status. "
                   "Points are approximate. Closed does not say whether access was gained or a road was stopped."
                   + ("" if found else " No case matches here. That does not show that none exists.")
                   + (" Not every overseas investment case gives its OIO number." if args.oio_consent else "")
                   + (" Only closed road stopping enquiries are published." if any(r["kind"] == "road-stopping" for r in rows)
                      and all(r["case_status"] == "Closed" for r in rows if r["kind"] == "road-stopping") else ""))}
    if args.near:
        meta |= {"near": list(args.near), "radius_km": args.radius_km or 25}
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["approx_lon"], r["approx_lat"]]},
                                  "properties": r} for r in shown], meta)
    return result_envelope(shown, meta)


def limit(text):
    if not text.isdigit() or not 1 <= int(text) <= 1000:
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 1000")
    return int(text)


def iso(text):
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a date such as 2024-07-01") from exc


def near(text):
    try:
        lat, lon = (float(p) for p in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be LAT,LON such as -44.7,169.1") from exc
    if not (-55 <= lat <= -25 and 160 <= abs(lon) <= 180):
        raise argparse.ArgumentTypeError("is not in New Zealand. Give latitude first, such as -44.7,169.1")
    return lat, lon


def radius(text):
    try:
        value = float(text)
    except ValueError:
        value = 0
    if not 0 < value <= 500:
        raise argparse.ArgumentTypeError("must be more than 0 and at most 500")
    return value


def consent(text):
    if not re.fullmatch(r"20\d{7}", text):
        raise argparse.ArgumentTypeError("must be a nine-digit OIO number such as 201510011")
    return text


def build_parser():
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("cases", help="cases by place, kind, status or date", allow_abbrev=False)
    find.add_argument("--kind", choices=list(KINDS))
    find.add_argument("--near", type=near, metavar="LAT,LON")
    find.add_argument("--radius-km", type=radius, help="with --near, default 25")
    add_spatial_arguments(find)
    find.add_argument("--case-status", type=str.casefold, choices=["active", "closed"])
    find.add_argument("--opened-from", type=iso)
    find.add_argument("--opened-to", type=iso)
    find.add_argument("--oio-consent", type=consent, help="OIO number, such as 201510011")
    find.add_argument("--limit", type=limit, default=50)
    find.add_argument("--json", action="store_true")
    return parser


def run(argv):
    # A box or point starts with a minus sign, which argparse would take for an option.
    argv = [*argv]
    for flag in ("--near", "--bbox"):
        if flag in argv[:-1]:
            at = argv.index(flag)
            argv[at:at + 2] = [f"{flag}={argv[at + 1]}"]
    info = provenance(SERVICE, OWNER, licence="CC BY 4.0")
    try:
        return cases(build_parser().parse_args(argv))
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Access case data could not be read: {exc}", info)


def show(result):
    meta = result["meta"]
    print(f"{OWNER} | {SERVICE} | retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']} of {meta['matched']} matching cases shown, {meta['searched']} searched")
    print(meta["notice"])
    if meta["skipped"] or meta["more_not_read"]:
        print(f"Partial: {len(meta['skipped'])} unreadable {[s['case_id'] for s in meta['skipped']]}"
              + ("; more cases exist than were read" if meta["more_not_read"] else ""))
    for row in result["results"]:
        label = row["tenure_review_name"] or ", ".join("OIO " + n for n in row["oio_consent_numbers"]) or "no name or number published"
        print(f"\nCase {row['case_id']} | {row['case_type']} | {label}")
        ended = f", closed {row['closed']}" if row["closed"] else ""
        print(f"  {row['case_status']} | opened {row['opened']}{ended} | about {row['approx_lat']}, {row['approx_lon']}"
              + (f", {row['distance_km']:g} km away" if "distance_km" in row else ""))
        detail = row["land_types"] + row["destinations"] + row["access_uses"]
        print(f"  {'; '.join(detail) or 'no land or destination recorded'}" + (f" | {row['note']}" if row["note"] else ""))


def main(argv):
    result = run(argv)
    if "--json" in argv or result.get("type") == "FeatureCollection" or "geojson" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        show(result)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
