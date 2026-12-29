#!/usr/bin/env python3
"""Read one radius search from the Australian Farmers’ Markets Association directory."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "farmersmarkets.org.au"
ROOT = "https://farmersmarkets.org.au"
LIMIT = 200
DAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
TIME = r"(?:0?[1-9]|1[0-2]):[0-5]\d [AP]M"
SCOPE = "Directory listings only. Dates, cancellations and schedule freshness unknown."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def timetable(markup):
    if not markup:
        return {}
    table = re.fullmatch(r'<table [^>]*class="wpsl-opening-hours">(.*?)</table>', markup.strip(), re.S)
    if not table:
        raise ValueError("Unexpected hours table")
    result = {}
    pattern = r"<tr><td>([^<]+)</td><td><time>([^<]+)</time></td></tr>"
    if re.sub(pattern, "", table[1]).strip():
        raise ValueError("Unrecognised hours row")
    for day, period in re.findall(pattern, table[1]):
        if day not in DAYS or day in result or not re.fullmatch(f"{TIME} - {TIME}", period):
            raise ValueError("Unrecognised or repeated day or time")
        result[day] = period
    return result


def location(raw):
    fields = ("store", "address", "address2", "city", "state", "zip", "lat", "lng", "id", "market_days", "hours")
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), str) for k in fields):
        raise ValueError("Missing or changed market field")
    row = {k: html.unescape(raw[k]).strip() or None for k in fields[:6]}
    if not raw["id"].isdigit() or not row["store"] or not row["state"]:
        raise ValueError("Missing market name, state or ID")
    lat, lon = (float(raw[k]) for k in ("lat", "lng"))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid market coordinates")
    days = html.unescape(raw["market_days"]).strip()
    hours = timetable(raw["hours"])
    mentioned = {d for d in DAYS if d.lower() in days.lower()}
    if not hours or not mentioned:
        warning = "Incomplete schedule. Market dates unknown."
    elif mentioned != set(hours):
        warning = "Conflicting weekdays. Do not assign these hours to a market day."
    else:
        warning = None
    row.update(id=raw["id"], latitude=lat, longitude=lon, market_days=days or None,
               hours=hours or None, schedule_warning=warning, time_zone="Market local time")
    return row


def meta():
    return provenance(ROOT + "/find-a-market/", "Australian Farmers’ Markets Association",
                      licence="© Australian Farmers’ Markets Association")


def flag_conflicts(rows):
    groups = {}
    for row in rows:
        key = tuple(plain(row[k]) for k in ("store", "city", "state"))
        if key[1] and row["hours"]:
            groups.setdefault(key, []).append(row)
    for group in groups.values():
        if any(row["hours"] != group[0]["hours"] for row in group):
            ids = ", ".join(row["id"] for row in group)
            warning = f"Listings {ids} share a name and locality but have different hours. Schedule unknown."
            for row in group:
                row["schedule_warning"] = " ".join(filter(None, (row["schedule_warning"], warning)))


def search(records, radius, bbox, geo, find=None):
    if records == "":  # The locator sends a JSON string for an empty radius.
        records = []
    elif not isinstance(records, list) or not records or len(records) > LIMIT:
        raise ValueError("Unexpected locator response")
    rows, skipped, seen = [], [], set()
    for index, item in enumerate(records, 1):
        identifier = item.get("id") if isinstance(item, dict) else None
        if isinstance(identifier, str) and identifier.isdigit():
            if identifier in seen:
                raise ValueError("Duplicate location ID")
            seen.add(identifier)
        try:
            rows.append(location(item))
        except ValueError:
            name = item.get("store") if isinstance(item, dict) else None
            label = html.unescape(name).strip() if isinstance(name, str) else ""
            skipped.append(f"listing {index}" + (f" ({label})" if label else ""))
    flag_conflicts(rows)
    capped = len(records) == LIMIT
    if bbox:
        w, s, e, n = bbox
        rows = [r for r in rows if w <= r["longitude"] <= e and s <= r["latitude"] <= n]
    if find:
        fields = ("store", "address", "address2", "city", "state", "zip")
        rows = [r for r in rows if any(find in plain(r[key]) for key in fields)]
    info = {**meta(), "radius_km": radius, "source_count": len(records), "limit": LIMIT,
            "returned": len(rows), "total": None if capped else len(records), "partial": capped or bool(skipped),
            "paging_complete": not capped, "scope": SCOPE, "data_date": None}
    if skipped:
        info.update(skipped=len(skipped), skipped_records=skipped)
        info["scope"] += f" Skipped {len(skipped)} invalid records: {', '.join(skipped)}."
    if records and not rows:
        if skipped or capped:
            return error_envelope(6, "Cannot verify matches in incomplete listing. " + info["scope"], info)
        raise InvalidInput("No matching listings in radius" if find else "No returned points in box")
    if not records:
        info["scope"] = "No locations listed within this radius. " + SCOPE
    if geo:
        features = [{"type": "Feature", "properties": r,
                     "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                    for r in rows]
        return geojson_envelope(features, info)
    return result_envelope(rows, info)


def check_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    query = parse_qs(actual.query, keep_blank_values=True, strict_parsing=True)
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or query != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search")


def fetch_json(url):
    data, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         timeout=15, allowed_hosts={HOST}, max_bytes=1_000_000)
    check_url(url, final)
    return json.loads(data.decode("utf-8-sig"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    near = parser.add_subparsers(required=True).add_parser("near", help="Find locations by WGS84 point", allow_abbrev=False)
    near.add_argument("latitude", type=float)
    near.add_argument("longitude", type=float)
    near.add_argument("--km", type=int, choices=(10, 25, 50, 100, 200, 500, 1000, 4000), default=50)
    near.add_argument("--find", type=plain, help="Local substring of name, address, city, state or postcode")
    near.add_argument("--json", action="store_true")
    add_spatial_arguments(near)
    try:
        args = parser.parse_args(argv)
        if args.find == "":
            raise InvalidInput("Use a nonblank search term")
        if not (-90 <= args.latitude <= 90 and -180 <= args.longitude <= 180):
            raise InvalidInput("Invalid WGS84 latitude or longitude")
        params = urlencode({"action": "store_search", "lat": args.latitude, "lng": args.longitude,
                            "max_results": LIMIT, "search_radius": args.km})
        data = fetch_json(ROOT + "/wp-admin/admin-ajax.php?" + params)
        return search(data, args.km, args.bbox, args.format == "geojson", args.find)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta())
    except ValueError as exc:
        return error_envelope(6, f"Locator format error: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['source_url']} • retrieved {info['retrieved_at']} • data date unknown")
        count = "partial" if info["partial"] else "complete"
        if info["total"] is None:
            count += ", total unknown"
        print(f"{info['returned']} of {info['source_count']} returned locations within {info['radius_km']} km ({count})")
        print(info["scope"])
        for row in data["results"]:
            print(f"{row['store']} • ID {row['id']} • {row['time_zone']}")
            print(", ".join(row[k] for k in ("address", "address2", "city", "state", "zip") if row[k]))
            print("Market days:", row["market_days"] or "unknown")
            if row["schedule_warning"]:
                print(row["schedule_warning"])
            print("Published hours:", row["hours"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
