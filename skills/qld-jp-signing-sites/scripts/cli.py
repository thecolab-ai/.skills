#!/usr/bin/env python3
"""Find Queensland community JP and Cdec signing sites in the government directory."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

PAGE = "https://www.qld.gov.au/justice/justices-peace-jps/find-jp-or-cdec"
HOSTS = {"www.qld.gov.au"}
DAYS = ("Mon", "Tues", "Wed", "Thurs", "Fri", "Sat", "Sun")
FIELDS = {
    "name": "Title", "area": "Location", "address_1": "Address 1", "address_2": "Address 2",
    "suburb": "Suburb", "services": "Services", "closure": "Closure", "description": "Description",
    "operating_hours": "Operating hours", "listing_updated": "Updated",
}
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Regular JP/Cdec sessions only (Queensland AEST, UTC+10). Read all notices first. "
          "Hours text and weekday table may differ. Missing values and live availability are unknown. "
          "Page modification does not confirm individual hours. Check the linked listing.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_directory(page):
    modified = re.search(r'<meta name="DCTERMS.modified" content="([0-9-]+)"', page)
    marker = "window.rawData = "
    if not modified or page.count(marker) != 1 or "</html>" not in page:
        raise ValueError("directory, page date or end of page missing")
    stamp = date.fromisoformat(modified[1])
    if not 0 <= (datetime.now(AEST).date() - stamp).days <= 180:
        raise ValueError(f"page date {stamp} is future or over 180 days old")
    before, after = page.split(marker)
    alerts = re.findall(r'<div\b[^>]*role="alert"[^>]*>(.*?)</div>', before, re.S)
    notices = [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", a)).split()) for a in alerts]
    if len(notices) != before.count('role="alert"') or not all(notices) or any("<div" in a for a in alerts):
        raise ValueError("unexpected page notice layout")
    raw, end = json.JSONDecoder().raw_decode(after)
    if not isinstance(raw, list) or not raw or not after[end:].startswith(";</script>"):
        raise ValueError("missing or incomplete site records")
    # The visible site list is paginated by JavaScript. All links are in the HTML.
    links = re.findall(r'<a href="' + re.escape(PAGE) + r'/view\?title=[^"]*">([^<>]+)</a>', after[end:])
    if len(links) != len(raw) or re.search(r'rel=["\x27]next["\x27]', page):
        raise ValueError("incomplete or paginated site list")
    names = {html.unescape(title) for title in links}
    rows = []
    strings = set(FIELDS.values()) | {f"{d} {part}" for d in DAYS for part in ("am", "pm")}
    for row in raw:
        if not isinstance(row, dict) or any(k not in row or not isinstance(row[k], (str, type(None))) for k in strings):
            raise ValueError("missing or changed site fields")
        item = {key: (row[col] or "").strip() or None for key, col in FIELDS.items()}
        name = item["name"]
        if not name or name not in names or not all(item[k] for k in ("suburb", "address_1", "services", "listing_updated")):
            raise ValueError("missing, duplicate or unlinked site")
        names.remove(name)
        if datetime.fromisoformat(item["listing_updated"]).date() > datetime.now(AEST).date():
            raise ValueError("future site update")
        postcode = str(row.get("Postcode"))
        if not re.fullmatch(r"[0-9]{4}", postcode):
            raise ValueError("missing or invalid postcode")
        lon, lat = row.get("Longitude"), row.get("Latitude")
        if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int)) and 137 <= lon <= 155 and -30 <= lat <= -9):
            raise ValueError("unexpected Queensland coordinates")
        item.update(postcode=postcode, longitude=lon, latitude=lat, url=PAGE + "/view?title=" + quote(name, safe=""))
        item["hours"] = {day: [row[f"{day} am"], row[f"{day} pm"]] for day in DAYS}
        rows.append(item)
    return rows, stamp, notices


def search(args):
    query = args.query.strip().casefold() if args.query is not None else None
    if (not query and not args.bbox) or query == "":
        raise InputError("provide a site name, suburb, postcode or --bbox and non-empty search terms")
    if query and query.isdecimal() and len(query) != 4:
        raise InputError("postcode must have four digits")
    if not 1 <= args.limit <= 500:
        raise InputError("--limit must be 1 to 500")
    options = dict(allowed_hosts=HOSTS, timeout=10, max_bytes=3_000_000)
    rows, updated, notices = parse_directory(nzfetch.fetch_text(PAGE, **options))
    matches = []
    for row in rows:
        if query and query != row["postcode"] and query not in row["name"].casefold() and query not in (row["suburb"] or "").casefold():
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        matches.append(row)
    if not matches:
        raise InputError("no matching directory listings for the supplied filters")
    meta = provenance(PAGE, "Queensland Government", licence="Creative Commons Attribution 4.0", latest_data=updated.isoformat())
    kept = matches[:args.limit]
    meta.update(page_notices=notices, directory_total=len(rows), matched=len(matches), returned=len(kept),
                complete=len(matches) == len(kept), caveat=CAVEAT)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"Queensland Government | {meta['returned']} of {meta['matched']} matches | page modified {meta['latest_data']}")
    print(f"{meta['source_url']} (retrieved {meta['retrieved_at']})")
    print(meta["caveat"])
    for notice in meta["page_notices"]:
        print(notice)
    for row in payload["results"]:
        print(f"\n{row['name']} — {row['url']}")
        print("Postcode:", row["postcode"])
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
    except ValueError as exc:
        code, message = 6, f"directory schema error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(PAGE, "Queensland Government"), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
