#!/usr/bin/env python3
"""Read one Brisbane public toilet directory page with hours and access notes."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/public-toilets-in-brisbane"
OWNER = "Brisbane City Council"
FLAGS = ("parking parkingaccessible keyrequired mlak24 mlakafterhours paymentrequired adultchange "
         "changingplaces byosling acshower acmlak babychange babycareroom male female unisex allgender "
         "ambulant accessible lhtransfer rhtransfer sharpsdisposal drinkingwater sanitarydisposal "
         "menspaddisposal shower").split()
NOTES = "addressnote parkingnote accessnote adultchangenote babychangenote openinghoursnote toiletnote".split()
NOTICE = ("Directory only. Opening and access unverified. Hours are Brisbane AEST. "
          "The Commonwealth does not guarantee accuracy, currency or completeness and accepts no risk.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    area = p.add_mutually_exclusive_group(required=True)
    area.add_argument("--suburb", help="full Brisbane suburb name")
    area.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--accessible", action="store_true")
    p.add_argument("--baby-change", action="store_true", dest="babychange")
    p.add_argument("--changing-places", action="store_true", dest="changingplaces")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        p.error("limit must be 1–100 and offset 0 to 10000 minus limit")
    if args.bbox:
        west, south, east, north = args.bbox
        where = f"in_bbox(geopoint,{south},{west},{north},{east})"
    else:
        args.suburb = args.suburb.strip()
        if not args.suburb or len(args.suburb) > 100 or any(not c.isalpha() and c not in " '-." for c in args.suburb):
            p.error("supply a literal suburb name")
        where = f'lower(town)="{args.suburb.lower()}"'
    args.required = [flag for flag in ("accessible", "babychange", "changingplaces") if getattr(args, flag)]
    for flag in args.required:
        where += f' and {flag}="True"'
    params = dict(where=where, order_by="facilityid", limit=args.limit, offset=args.offset)
    return args, URL + "/records?" + urlencode(params)


def record(row, args):
    item = {}
    for key in ("facilityid", "name", "town", "address1", "facilitytype", "openinghours", "url", *NOTES):
        value = row[key]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"invalid {key}")
        item[key] = value.strip() or None if value else None
    if not item["facilityid"] or not item["facilityid"].isdigit() or not item["name"] or not item["town"]:
        raise ValueError("missing facility identity")
    link = urlsplit(item["url"] or "")
    if (link.scheme != "https" or link.netloc != "toiletmap.gov.au" or link.query or link.fragment
            or link.path != "/facility/" + item["facilityid"]):
        raise ValueError("unexpected facility link")
    for key in FLAGS:
        if row[key] not in ("True", "False", None):
            raise ValueError(f"unknown {key} value")
        item[key] = None if row[key] is None else row[key] == "True"
    lon, lat = row["geopoint"]["lon"], row["geopoint"]["lat"]
    if not (152 < lon < 154 and -28 < lat < -27):
        raise ValueError("unexpected Brisbane coordinates")
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError("point outside bounding box")
    elif item["town"].casefold() != args.suburb.casefold():
        raise ValueError("unexpected suburb")
    if not all(item[key] for key in args.required):
        raise ValueError("facility outside requested filters")
    return dict(item, longitude=lon, latitude=lat)


def parse(data, args):
    total, rows = data["total_count"], data["results"]
    if type(total) is not int or total < 0 or not isinstance(rows, list):
        raise ValueError("invalid results or total_count")
    if total == 0:
        raise InvalidInput("no matching facilities reported, check spelling or broaden filters")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matching records")
    if len(rows) != min(args.limit, total - args.offset):
        raise ValueError("incomplete directory page")
    records = [record(row, args) for row in rows]
    if len({r["facilityid"] for r in records}) != len(records):
        raise ValueError("duplicate facility ID")
    end = args.offset + len(records)
    return records, dict(total_count=total, offset=args.offset, returned=len(records),
                         next_offset=end if end < total else None, paging_finished=end == total,
                         partial=len(records) < total, warning=NOTICE)


def fetch(url):
    return nzfetch.fetch_json(url, timeout=10, allowed_hosts=[HOST], max_bytes=600000)


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | "
          f"data processed {meta['latest_data']}\n{meta['warning']}")
    print(f"{len(rows)} of {meta['total_count']} facilities | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    labels = {None: "unknown", True: "yes", False: "no"}
    for r in rows:
        print(f"{r['name']} | {r['address1'] or 'address unknown'}, {r['town']} | {r['url']}")
        print(f"  Listed hours {r['openinghours'] or 'unknown'}")
        print("  " + " | ".join(f"{key} {labels[r[key]]}" for key in
                                ("accessible", "babychange", "changingplaces", "keyrequired",
                                 "mlak24", "mlakafterhours", "paymentrequired")))
        for key in NOTES:
            if r[key]:
                print(f"  {key} — {r[key]}")


def feature(row):
    return {"type": "Feature", "properties": row,
            "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = URL
    try:
        args, url = arguments(argv)
        processed = fetch(URL)["metas"]["default"]["data_processed"]
        updated = datetime.fromisoformat(processed.replace("Z", "+00:00"))
        if updated.tzinfo is None or updated > datetime.now(timezone.utc):
            raise ValueError("directory data processing time missing, stale or in the future")
        rows, page = parse(fetch(url), args)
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
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=processed)
    meta.update(page)
    if datetime.now(timezone.utc) - updated > timedelta(days=3):
        meta["warning"] += " Stale council data. Current details unknown."
    meta["attribution"] = ("Brisbane City Council, based on National Public Toilet Map, Department of Health "
                           "and Aged Care, Australia (CC BY 3.0 AU), and ABS data")
    if args.format == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in rows], meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
