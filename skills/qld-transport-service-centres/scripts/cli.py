#!/usr/bin/env python3
"""Find Queensland transport and motoring service centres in the government directory."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

PAGE = "https://www.data.qld.gov.au/dataset/transport-csc/resource/81d78d4f-0cad-4145-9fe6-43526036cabf"
HOSTS = {"www.data.qld.gov.au"}
RESOURCE = ("https://www.data.qld.gov.au/dataset/4230fde1-293f-4070-b0b8-e60047e22dba/"
            "resource/81d78d4f-0cad-4145-9fe6-43526036cabf")
DAYS = ("Mon", "Tues", "Wed", "Thurs", "Fri", "Sat", "Sun")
FIELDS = {
    "name": "Title", "type": "Type", "address_1": "Address 1", "address_2": "Address 2",
    "suburb": "Suburb", "postcode": "Postcode", "address_details": "AddressDetails",
    "phone": "Phone", "notice": "MainAlert", "closure": "Closure", "holiday": "Holiday",
    "hours_notice": "TimeAlert", "service_notice": "ServiceAlert", "services": "Services",
    "not_offered": "servicesnotoffered", "accessibility": "Wheelchair", "listing_updated": "Last updated",
}
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Directory only. Check closure, relocation and service notices alongside regular hours "
          "(Queensland AEST, UTC+10). Missing fields are unknown. A mention can be an exclusion.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def discover(page):
    updated = re.search(r'Data last updated\s*</th>\s*<td[^>]*>\s*([^<]+)</td>', page)
    checksum = re.search(r'>Hash</th>\s*<td>([a-f0-9]{32})</td>', page)
    links = set(re.findall(r'resource-btn" href="(' + re.escape(RESOURCE) + r'/download/[\w.-]+\.csv)"', page))
    if not updated or not checksum or len(links) != 1:
        raise ValueError("directory download link, checksum or update date missing")
    stamp = datetime.strptime(updated[1].strip(), "%d %B %Y").date()
    return links.pop(), stamp, checksum[1]


def field(value):
    text = re.sub(r"<br\s*/?>", "\n", value.strip(), flags=re.I)
    text = re.sub(r"^####Services (?:not )?offered at this location####", "", text, flags=re.I).strip()
    return None if text in ("", "NA") else text


def parse_centres(body, checksum):
    # Compare the complete CSV with the portal's file checksum before filtering.
    if hashlib.md5(body, usedforsecurity=False).hexdigest() != checksum:
        raise ValueError("CSV checksum mismatch (incomplete or changed download)")
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1252")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    required = set(FIELDS.values()) | {"URL", "Longitude", "Latitude"}
    required.update(f"{d} {part}" for d in DAYS for part in ("am", "pm"))
    headers = reader.fieldnames or []
    if not required.issubset(headers) or len(headers) != len(set(headers)):
        raise ValueError("transport directory columns changed")
    rows, seen = [], set()
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("incomplete directory row")
        item = {key: field(row[col]) for key, col in FIELDS.items()}
        name = item["name"]
        if not name or name in seen or not re.fullmatch(r"[0-9]{4}", item["postcode"] or ""):
            raise ValueError("missing or duplicate name or invalid postcode")
        seen.add(name)
        lon, lat = float(row["Longitude"]), float(row["Latitude"])
        if not (137 <= lon <= 155 and -30 <= lat <= -9):
            raise ValueError("unexpected Queensland coordinates")
        if not row["URL"].startswith("/transport/contacts/"):
            raise ValueError("unexpected centre link")
        item.update(longitude=lon, latitude=lat, url="https://www.qld.gov.au" + quote(row["URL"], safe="/?=&%#"))
        item["hours"] = {day: [field(row[f"{day} am"]), field(row[f"{day} pm"])] for day in DAYS}
        rows.append(item)
    if not rows:
        raise ValueError("directory has no listings")
    return rows


def search(args):
    query = args.query.strip().casefold() if args.query is not None else None
    if (not query and not args.bbox) or query == "" or (args.mentions is not None and not args.mentions.strip()):
        raise InputError("provide a centre name, suburb, postcode or --bbox and non-empty search terms")
    if query and query.isdecimal() and len(query) != 4:
        raise InputError("postcode must have four digits")
    if not 1 <= args.limit <= 500:
        raise InputError("--limit must be 1 to 500")
    options = dict(allowed_hosts=HOSTS, timeout=10, max_bytes=2_000_000)
    url, updated, checksum = discover(nzfetch.fetch_text(PAGE, **options))
    age = (datetime.now(AEST).date() - updated).days
    if age < 0 or age > 30:
        raise ValueError(f"directory date {updated} is future or over 30 days old")
    body, _, _ = nzfetch.fetch_bytes(url, **options)
    rows = parse_centres(body, checksum)
    matches = []
    for row in rows:
        if query and query != row["postcode"] and query not in row["name"].casefold() and query not in (row["suburb"] or "").casefold():
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        if args.mentions and not any(args.mentions.strip().casefold() in (row[k] or "").casefold()
                                     for k in ("services", "not_offered", "service_notice", "notice", "hours_notice")):
            continue
        matches.append(row)
    if not matches:
        raise InputError("no matching directory listings for the supplied filters")
    meta = provenance(url, "Queensland Government", licence="Creative Commons Attribution 4.0", latest_data=updated.isoformat())
    kept = matches[:args.limit]
    meta.update(directory_total=len(rows), matched=len(matches), returned=len(kept),
                complete=len(matches) == len(kept), caveat=CAVEAT)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"Queensland Government | {meta['returned']} of {meta['matched']} matches | updated {meta['latest_data']}")
    print(f"{meta['source_url']} (retrieved {meta['retrieved_at']})")
    print(meta["caveat"])
    for row in payload["results"]:
        print(f"\n{row['name']} — {row['url']}")
        for key in FIELDS:
            if key != "name" and row[key]:
                print(f"{key.replace('_', ' ').capitalize()}: {row[key]}")
        for day, pair in row["hours"].items():
            if any(pair):
                print(f"{day}: {pair[0] or '?'} | {pair[1] or '?'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("search")
    cmd.add_argument("query", nargs="?", help="part of name or suburb, or exact postcode")
    cmd.add_argument("--mentions", help="text in services, exclusions or notices")
    cmd.add_argument("--limit", type=int, default=10)
    cmd.add_argument("--json", action="store_true")
    add_spatial_arguments(cmd)
    machine = "--json" in argv or "--format=geojson" in argv or ("--format" in argv and "geojson" in argv)
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, csv.Error) as exc:
        code, message = 6, f"directory schema error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(PAGE, "Queensland Government"), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
