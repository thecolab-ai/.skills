#!/usr/bin/env python3
"""Find Brisbane City Council dog off-leash areas and their mapped facilities."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/park-dog-off-leash-areas"
OWNER = "Brisbane City Council"
FENCES = {"full": "FULLY FENCED", "partial": "PARTIALLY FENCED", "none": "UNFENCED"}
FLAGS = ("lighting", "small_dog_enclosure", "dog_agility_equipment")
FIELDS = ("objectid", "park_number", "park_name", "suburb", "fencing", *FLAGS, "geo_point_2d")
NOTICE = "Council inventory only. Each record describes an off-leash area within a park. Current access unknown."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def term(value):
    clean = value.strip().upper()
    if not clean or len(clean) > 100 or any(not c.isalnum() and c not in " .'-()" for c in clean):
        raise argparse.ArgumentTypeError("expected a park or suburb name")
    return clean


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", type=term, help="exact suburb")
    p.add_argument("--park", type=term, help="part of park name")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--fencing", choices=FENCES)
    p.add_argument("--lighting", action="store_true")
    p.add_argument("--small-dogs", action="store_true", dest="small_dog_enclosure")
    p.add_argument("--agility", action="store_true", dest="dog_agility_equipment")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        p.error("limit must be 1–100 and offset 0 to 10000 minus limit")
    args.exact = {flag: "YES" for flag in FLAGS if getattr(args, flag)}
    if args.suburb:
        args.exact["suburb"] = args.suburb
    if args.fencing:
        args.exact["fencing"] = FENCES[args.fencing]
    return args, records_url(args, 100 if args.park else args.limit, 0 if args.park else args.offset)


def records_url(args, limit, offset):
    clauses = [f'{key}="{value}"' for key, value in args.exact.items()]
    if args.bbox:
        west, south, east, north = args.bbox
        clauses.append(f"in_bbox(geo_point_2d,{south},{west},{north},{east})")
    fields = ",".join(FIELDS) + (",geo_shape" if args.format == "geojson" else "")
    params = dict(select=fields, order_by="park_name,objectid", limit=limit, offset=offset)
    if clauses:
        params["where"] = " and ".join(clauses)
    return URL + "/records?" + urlencode(params)


def check_geometry(geometry):
    shape, coords = geometry["type"], geometry["coordinates"]
    if shape not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        raise ValueError("expected a dog park polygon")
    for polygon in ([coords] if shape == "Polygon" else coords):
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("empty polygon")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("invalid polygon ring")
            for lon, lat in ring:
                if not (152 < lon < 154 and -28 < lat < -27):
                    raise ValueError("invalid WGS84 coordinates")


def record(row, args):
    item = {key: row[key] for key in FIELDS if key != "geo_point_2d"}
    if not all(isinstance(v, str) and v.strip() and "\ufffd" not in v for v in item.values()):
        raise ValueError("invalid park attributes")
    if item["fencing"] not in FENCES.values() or any(item[flag] not in ("YES", "NO") for flag in FLAGS):
        raise ValueError("unknown facility value")
    if any(item[key] != value for key, value in args.exact.items()):
        raise ValueError("unexpected record outside filters")
    if args.park and args.park not in item["park_name"].upper():
        raise ValueError("unexpected park name")
    lon, lat = row["geo_point_2d"]["lon"], row["geo_point_2d"]["lat"]
    west, south, east, north = args.bbox or (152, -28, 154, -27)
    if not (152 < lon < 154 and -28 < lat < -27 and west <= lon <= east and south <= lat <= north):
        raise ValueError("invalid park reference point")
    return dict(item, longitude=lon, latitude=lat)


def parse(data, args):
    total, rows = data["total_count"], data["results"]
    if type(total) is not int or total < 0 or not isinstance(rows, list):
        raise ValueError("invalid page count")
    if total == 0:
        raise InvalidInput("no listed off-leash areas match, check spelling or broaden filters")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    if len(rows) != min(args.limit, total - args.offset):
        raise ValueError("incomplete off-leash directory page")
    records = [record(row, args) for row in rows]
    if len({r["objectid"] for r in records}) != len(records):
        raise ValueError("duplicate off-leash area ID")
    if args.format == "geojson":
        for i, row in enumerate(rows):
            geometry = row["geo_shape"]["geometry"]
            check_geometry(geometry)
            records[i] = dict(type="Feature", properties=records[i], geometry=geometry)
    end = args.offset + len(records)
    return records, dict(total_count=total, offset=args.offset, returned=len(records),
                         next_offset=end if end < total else None, paging_finished=end == total,
                         partial=len(records) < total, warning=NOTICE)


def fetch(url):
    return nzfetch.fetch_json(url, timeout=10, allowed_hosts=[HOST], max_bytes=2000000)


def fetch_page(url, args):
    data = fetch(url)
    if not args.park:
        return data
    # ODS LIKE matches words, so search the bounded inventory locally.
    total = data["total_count"]
    if type(total) is not int or not 0 <= total <= 500:
        raise ValueError("unexpected off-leash inventory size")
    matches, seen = [], set()
    for offset in range(0, max(1, total), 100):
        if offset:
            data = fetch(records_url(args, 100, offset))
        rows = data["results"]
        if data["total_count"] != total or not isinstance(rows, list) or len(rows) != min(100, total - offset):
            raise ValueError("incomplete or changing park inventory")
        for row in rows:
            name = row["park_name"]
            if not isinstance(name, str) or not name.strip() or "\ufffd" in name or row["objectid"] in seen:
                raise ValueError("invalid or duplicate park record")
            seen.add(row["objectid"])
            if args.park in name.upper():
                matches.append(row)
    return dict(total_count=len(matches), results=matches[args.offset:args.offset + args.limit])


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']}\n{NOTICE}")
    print(f"{len(rows)} of {meta['total_count']} areas | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for r in rows:
        print(f"{r['park_name']} ({r['suburb']}) | {r['longitude']}, {r['latitude']} (lon, lat)\n"
              f"  {r['fencing']} | lighting {r['lighting']} | small dog enclosure {r['small_dog_enclosure']} | "
              f"agility equipment {r['dog_agility_equipment']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args, url = arguments(argv)
        data = fetch(URL)["metas"]["custom"]
        updated = date.fromisoformat(data["last-updated-custom"])
        due = date.fromisoformat(data["update-due-custom"])
        if not updated <= datetime.now(timezone(timedelta(hours=10))).date() <= due:
            raise ValueError("council inventory overdue or future dated")
        rows, page = parse(fetch_page(url, args), args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(page)
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
