#!/usr/bin/env python3
"""Look up City of Melbourne drinking fountains and barbecues."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets"
OWNER = "City of Melbourne"
KINDS = {"bbq": ("public-barbecues", "Barbeque"), "fountain": ("drinking-fountains", "Drinking Fountain")}
FIELDS = ("assetid", "type", "description", "locationdescription", "propertyname", "evaluationdate")
NOTICE = "Council inventory only. Current condition, access and availability unknown."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--kind", choices=KINDS, required=True)
    p.add_argument("--search", help="part of a park, street or location description")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        p.error("limit must be 1–100 and offset nonnegative")
    if args.search is not None:
        args.search = args.search.strip().casefold()
        if not args.search:
            p.error("supply a location search term")
    return args


def record(row, expected, processed):
    item = {key: row[key] for key in FIELDS}
    for key, value in item.items():
        if key in ("propertyname", "evaluationdate") and value is None:
            continue
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"invalid {key}")
    if item["type"] != expected or not item["assetid"].isdigit():
        raise ValueError("unexpected asset type or ID")
    if item["evaluationdate"] and date.fromisoformat(item["evaluationdate"]) > processed.date():
        raise ValueError("evaluation after inventory date")
    lon, lat = row["geo_point_2d"]["lon"], row["geo_point_2d"]["lat"]
    if not (144 < lon < 146 and -39 < lat < -37):
        raise ValueError("invalid WGS84 point")
    return dict(item, longitude=lon, latitude=lat)


def fetch(url):
    return nzfetch.fetch_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)


def lookup(args, url):
    info = fetch(url)["metas"]["default"]
    count = info["records_count"]
    if type(count) is not int or count < 1:
        raise ValueError("missing inventory count")
    stamp = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or not timedelta(0) <= datetime.now(timezone.utc) - stamp <= timedelta(days=366):
        raise ValueError("undated, stale or future inventory")
    local = stamp.astimezone(ZoneInfo("Australia/Melbourne"))
    export = url + "/exports/json?" + urlencode(dict(select=",".join((*FIELDS, "geo_point_2d")), limit=-1))
    rows = fetch(export)
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("incomplete or changing inventory")
    assets = [record(row, KINDS[args.kind][1], local) for row in rows]
    if len({a["assetid"] for a in assets}) != count:
        raise ValueError("duplicate asset ID")
    if args.search:
        assets = [a for a in assets if args.search in a["locationdescription"].casefold()
                  or args.search in (a["propertyname"] or "").casefold()]
    if args.bbox:
        w, s, e, n = args.bbox
        assets = [a for a in assets if w <= a["longitude"] <= e and s <= a["latitude"] <= n]
    total = len(assets)
    if not total:
        raise InvalidInput("no listed assets match, check spelling or broaden filters")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matches")
    assets.sort(key=lambda a: int(a["assetid"]))
    page = assets[args.offset:args.offset + args.limit]
    end = args.offset + len(page)
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
    meta.update(total_count=total, inventory_count=count, offset=args.offset, returned=len(page),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=len(page) < total, warning=NOTICE)
    if args.format == "geojson":
        page = [dict(type="Feature", properties=a, geometry=dict(type="Point",
                coordinates=[a["longitude"], a["latitude"]])) for a in page]
    return page, meta


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | processed {meta['latest_data']}\n{NOTICE}")
    print(f"{len(rows)} of {meta['total_count']} assets | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for r in rows:
        print(f"{r['assetid']} | {r['description']} | evaluated {r['evaluationdate'] or 'unknown'}")
        print(f"  {r['locationdescription']} | {r['longitude']}, {r['latitude']} (lon, lat)")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args = arguments(argv)
        url = URL + "/" + KINDS[args.kind][0]
        rows, meta = lookup(args, url)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid inventory: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
