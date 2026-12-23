#!/usr/bin/env python3
"""Locate ACT Government playgrounds by suburb, name, shade or parking."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services1.arcgis.com"
URL = ("https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/"
       "ACTGOV_Playground_Assets_Point/FeatureServer/0")
OWNER = "Australian Capital Territory"
TERMS = "https://www.actmapi.act.gov.au/terms-and-conditions"
CREDIT = "ACTGOV Playground Assets Point from ACTmapi © Australian Capital Territory. Filtered and reformatted."
NOTICE = "Selected ACT assets. Current opening, parking availability and actual shade unknown."
FIELDS = ("ASSET_ID", "ASSET_SUB_TYPE", "ASSET_NAME", "SUBURB", "OPERATIONAL_STATE", "PARKING",
          "SHADE_LEVEL", "SHADE_DESCRIPTION", "LOCATION", "LAST_EDITED_DATE")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", help="whole suburb name")
    p.add_argument("--name", help="substring of playground name or location")
    p.add_argument("--shade", help="exact source shade level, e.g. GOOD")
    p.add_argument("--parking", help="exact source parking category, e.g. ON STREET")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        p.error("limit must be 1–100 and offset nonnegative")
    for key in ("suburb", "name", "shade", "parking"):
        value = getattr(args, key)
        if value is not None:
            if not value.strip():
                p.error(f"empty {key} filter")
            setattr(args, key, value.strip().casefold())
    return args


def instant(ms):
    if type(ms) is not int or ms <= 0:
        raise ValueError("invalid edit timestamp")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def record(feature, stamp):
    attrs = feature["attributes"]
    item = {}
    for key in FIELDS:
        value = attrs[key]
        if key == "LAST_EDITED_DATE":
            edited = instant(value)
            if edited > stamp:
                raise ValueError("record newer than layer")
            value = edited.isoformat()
        elif key in ("PARKING", "SHADE_LEVEL", "SHADE_DESCRIPTION") and value is None:
            pass
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"invalid {key}")
        item[key.lower()] = value
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if not (148 < lon < 150 and -36.1 < lat < -35):
        raise ValueError("invalid ACT point")
    return dict(item, longitude=lon, latitude=lat)


def fetch(path="", **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = nzfetch.fetch_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(args):
    stamp = instant(fetch()["editingInfo"]["dataLastEditDate"])
    if not timedelta(0) <= datetime.now(timezone.utc) - stamp <= timedelta(days=366):
        raise ValueError("stale or future layer edit date")
    count = fetch("/query", where="1=1", returnCountOnly="true")["count"]
    if type(count) is not int or not 0 < count <= 2000:
        raise ValueError("invalid count or layer exceeds single response limit")
    data = fetch("/query", where="1=1", outFields=",".join(FIELDS), outSR=4326)
    rows = data["features"]
    if not isinstance(rows, list) or len(rows) != count or data["spatialReference"]["wkid"] != 4326:
        raise ValueError("incomplete or unexpected map layer")
    assets = [record(row, stamp) for row in rows]
    if len({a["asset_id"] for a in assets}) != count:
        raise ValueError("duplicate asset ID")
    for key, value in (("suburb", args.suburb), ("shade_level", args.shade), ("parking", args.parking)):
        if value:
            assets = [a for a in assets if (a[key] or "").casefold() == value]
    if args.name:
        assets = [a for a in assets if args.name in a["asset_name"].casefold() or args.name in a["location"].casefold()]
    if args.bbox:
        w, s, e, n = args.bbox
        assets = [a for a in assets if w <= a["longitude"] <= e and s <= a["latitude"] <= n]
    total = len(assets)
    if not total:
        raise InvalidInput("no listed assets match, check spelling or broaden filters")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matches")
    assets.sort(key=lambda a: a["asset_id"])
    page = assets[args.offset:args.offset + args.limit]
    end = args.offset + len(page)
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
    meta.update(total_count=total, inventory_count=count, offset=args.offset, returned=len(page),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=len(page) < total, warning=NOTICE, attribution=CREDIT, terms_and_disclaimer=TERMS)
    if args.format == "geojson":
        page = [dict(type="Feature", properties=a, geometry=dict(type="Point",
                coordinates=[a["longitude"], a["latitude"]])) for a in page]
    return page, meta


def display(rows, meta):
    print(f"{CREDIT}\n{URL}\nTerms and disclaimer: {TERMS}")
    print(f"Retrieved {meta['retrieved_at']} | layer edited {meta['latest_data']}\n{NOTICE}")
    print(f"{len(rows)} of {meta['total_count']} matches | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for r in rows:
        print(f"{r['asset_id']} | {r['asset_name']} | {r['suburb']} | {r['operational_state']}")
        print(f"  {r['location']} | {r['longitude']}, {r['latitude']} (lon, lat) | edited {r['last_edited_date']}")
        print(f"  Shade {r['shade_level'] or 'unknown'} ({r['shade_description'] or 'unknown'})"
              f" | parking {r['parking'] or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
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
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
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
