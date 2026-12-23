#!/usr/bin/env python3
"""Find NSW EPA Community Recycling Centre listings and household item categories."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.epa.nsw.gov.au"
URL = ("https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/"
       "household-recycling-overview/find-crcs-or-hcco")
OWNER = "NSW Environment Protection Authority"
NOTICE = ("Households only. Includes mobile services. Preserve restrictions and site notes. "
          "Current opening and acceptance unknown. Date applies to the finder page only.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--council", help="part of the EPA council or regional organisation label")
    p.add_argument("--place", help="text in site name or description, including address")
    p.add_argument("--item", help="whole EPA household item category, e.g. Paint")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--limit", type=int, default=20, help="1–100 per page")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        p.error("limit must be 1–100 and offset nonnegative")
    for key in ("council", "place", "item"):
        value = getattr(args, key)
        if value is not None:
            if not value.strip():
                p.error(f"empty {key} filter")
            setattr(args, key, value.strip().casefold())
    return args


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid listing field")
    return value.strip()


def notes(value):
    lines = re.sub(r"<br\s*/?>", "\n", text(value), flags=re.I)
    lines = re.sub(r"</?(?:p|a|strong|b)(?:\s+[^>]*)?>", "", lines, flags=re.I)
    if "<" in lines or ">" in lines:
        raise ValueError("unrecognised site note markup")
    return text("\n".join(" ".join(line.split()) for line in html.unescape(lines).splitlines() if line.strip()))


def record(pin):
    items = pin["household_items"]
    if not isinstance(items, list) or not items:
        raise ValueError("missing item list")
    lon, lat = pin["location"]["lng"], pin["location"]["lat"]
    if not (140 < lon < 154 and -38 < lat < -28):
        raise ValueError("invalid NSW point")
    return dict(id=text(pin["id"]), name=text(pin["title"]), council=text(pin["council"]["title"]),
                site_notes=notes(pin["description"]), household_items=[text(i["title"]) for i in items],
                longitude=lon, latitude=lat)


def lookup(args):
    page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
    dates = re.findall(r'<time datetime="([0-9-]+)"[^>]*>\s*Updated ', page)
    datasets = re.findall(r' data-crc-pins="([^"]+)"', page)
    if len(dates) != 1 or len(datasets) != 1 or "</html>" not in page:
        raise ValueError("missing or ambiguous directory or update date")
    updated = date.fromisoformat(dates[0])
    age = datetime.now(ZoneInfo("Australia/Sydney")).date() - updated
    if not 0 <= age.days <= 366:
        raise ValueError("directory future dated or older than one year")
    pins = json.loads(html.unescape(datasets[0]))
    if not isinstance(pins, list) or not pins:
        raise ValueError("missing directory records")
    count = len(pins)
    assets = [record(pin) for pin in pins]
    if len({a["id"] for a in assets}) != count:
        raise ValueError("duplicate recycling centre ID")
    if args.council:
        assets = [a for a in assets if args.council in a["council"].casefold()]
    if args.place:
        assets = [a for a in assets if args.place in a["name"].casefold() or args.place in a["site_notes"].casefold()]
    if args.item:
        assets = [a for a in assets if any(args.item == item.casefold() for item in a["household_items"])]
    if args.bbox:
        w, s, e, n = args.bbox
        assets = [a for a in assets if w <= a["longitude"] <= e and s <= a["latitude"] <= n]
    total = len(assets)
    if not total:
        raise InvalidInput("no listed recycling listings match, check spelling or broaden filters")
    if args.offset >= total:
        raise InvalidInput(f"offset outside {total} matches")
    assets.sort(key=lambda a: a["name"])
    page = assets[args.offset:args.offset + args.limit]
    end = args.offset + len(page)
    meta = provenance(URL, OWNER, licence="CC BY 4.0 unless excluded", latest_data=updated.isoformat())
    meta.update(total_count=total, inventory_count=count, offset=args.offset, returned=len(page),
                next_offset=end if end < total else None, paging_finished=end == total,
                partial=len(page) < total, warning=NOTICE, attribution=f"© State of New South Wales through the NSW Environment Protection Authority {updated.year}")
    if args.format == "geojson":
        page = [dict(type="Feature", properties=a, geometry=dict(type="Point",
                coordinates=[a["longitude"], a["latitude"]])) for a in page]
    return page, meta


def display(rows, meta):
    print(f"{meta['attribution']} | {URL}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']}\n{NOTICE}")
    print(f"{len(rows)} of {meta['total_count']} matches | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
    for r in rows:
        print(f"{r['name']} | {r['council']} | {r['longitude']}, {r['latitude']} (lon, lat)")
        print(r["site_notes"])
        print("Listed household items: " + ", ".join(r["household_items"]))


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
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory: "}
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
