#!/usr/bin/env python3
"""Read the NZ Access and Choice wellbeing service map."""
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "www.healthnz.govt.nz"
URL = f"https://{HOST}/health-topics/mental-health/where-to-get-help/wellbeing-support"
OWNER = "Health New Zealand | Te Whatu Ora"
LICENCE = "© Health NZ or Crown. CC BY 4.0 with exclusions. Filtered and reformatted."
TYPES = {"youth": "Youth", "gp": "GP", "maori": "Kaupapa Māori", "pacific": "Pacific"}
NOTICE = ("Page update only. Listings may be outdated. Eligibility, capacity and appointment times unknown. "
          "Phone text as listed, unverified. Map pins may represent mobile services. Text matches can include excluded areas.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def parse(page, warnings=None):
    if "</html>" not in page or "</lazy-load-map>" not in page:
        raise ValueError("Incomplete map page")
    empty_page.whole_list(page)
    stamp, = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"', page)
    if date.fromisoformat(stamp) > datetime.now(NZ).date():
        raise ValueError("Future page date")
    attrs, = re.findall(r"<lazy-load-map\b([^>]*)>", page)
    raw, = re.findall(r'\bgeojson="([^"]+)"', attrs)
    filters, = re.findall(r'filter-options="([^"]+)"', attrs)
    if sorted(empty_page.no_error(json.loads(html.unescape(filters)))) != sorted(TYPES.values()):
        raise ValueError("Changed service categories")
    data = empty_page.no_error(json.loads(html.unescape(raw)))
    if data["type"] != "FeatureCollection" or not isinstance(data["features"], list):
        raise ValueError("Missing map")
    rows = []
    if warnings is None:
        warnings = []
    markers = [f.get("properties") if isinstance(f, dict) else None for f in data["features"]]
    ids = Counter(p["ID"] for p in markers if isinstance(p, dict) and type(p.get("ID")) is int)
    for index, (feature, prop) in enumerate(zip(data["features"], markers), 1):
        label = f"marker {index}"
        try:
            if not isinstance(prop, dict) or not isinstance(prop.get("Name"), str) or not prop["Name"].strip():
                raise ValueError("Missing provider name")
            label += f" ({prop['Name']})"
            geo = feature["geometry"]
            if feature["type"] != "Feature" or geo["type"] != "Point" or not isinstance(geo["coordinates"], list):
                raise ValueError("Changed map marker")
            lon, lat = map(float, geo["coordinates"])
            if (not (165 <= lon <= 180 and -48 <= lat <= -33)
                    or lon != float(prop["Longitude"]) or lat != float(prop["Latitude"])):
                raise ValueError("Unexpected coordinates")
            kinds = prop["Filters"]
            if (not isinstance(kinds, list) or not kinds or not set(kinds) <= set(TYPES.values())
                    or type(prop["ID"]) is not int or ids[prop["ID"]] != 1):
                raise ValueError("Invalid service or duplicate ID")
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            warnings.append(f"Skipped {label}: {exc}")
            continue
        row = dict(id=prop["ID"], name=prop["Name"], types=kinds, longitude=lon, latitude=lat)
        for key in ("ServiceName", "Address", "Website", "Phone", "Details"):
            value = prop.get(key)
            if value is not None and not isinstance(value, str):
                warnings.append(f"{label}: unreadable {key}, left blank")
                value = None
            row["service" if key == "ServiceName" else key.lower()] = value
        rows.append(row)
    if not rows or (not warnings and {t for r in rows for t in r["types"]} != set(TYPES.values())):
        raise ValueError("Empty or incomplete map")
    return stamp, rows


def matches(row, args):
    if args.type and TYPES[args.type] not in row["types"]:
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
            return False
    return args.search is None or any(fold(args.search.strip()) in fold(row[k] or "")
                                      for k in ("name", "service", "address", "details"))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", choices=TYPES)
    parser.add_argument("--search", help="substring of provider, address, service or notes")
    parser.add_argument("--page", type=int, default=1, help="local page, 20 listings per page")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.page < 1 or args.search is not None and not fold(args.search.strip()):
            raise Invalid("Use positive pages and non-empty search terms")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=4000000, same_page=True)
        warnings = []
        stamp, rows = parse(page, warnings)
        selected = [r for r in rows if matches(r, args)]
        start = (args.page - 1) * 20
        if start >= len(selected):
            if warnings:
                raise ValueError("No matching entries on partial map page. " + " ".join(warnings))
            raise Invalid("No matching map entries on this page. Check filters and page number.")
        part = selected[start:start+20]
        more = start + len(part) < len(selected)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(page_updated=stamp, map_entries=len(rows), total=len(selected), returned=len(part),
                    page=args.page, paging_complete=not more, next_page=args.page+1 if more else None,
                    notice=NOTICE, coordinates="WGS84 longitude, latitude in decimal degrees")
        if warnings:
            meta.update(partial=True, warnings=warnings,
                        skipped=sum(w.startswith("Skipped ") for w in warnings))
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in part], meta)
        return result_envelope(part, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify the wellbeing map ({exc}). Check Health NZ.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| page updated", meta["page_updated"], "| retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "matches | page", meta["page"], "| next", meta["next_page"])
        print(NOTICE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["name"], "|", ", ".join(row["types"]), "|", row["address"] or "address unknown")
            print("  ", " | ".join(dict.fromkeys(row[k] for k in ("service", "phone",
                                                                   "website", "details") if row[k])))
        print(LICENCE, URL)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
