#!/usr/bin/env python3
"""Find listed Brisbane community recycling and composting hubs."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/"
KINDS = {"recycling": "community-recycling-hub-locations", "compost": "community-composting-hub-locations"}
OWNER = "Brisbane City Council"
NOTICE = ("Directory only. Trial sites and item lists can change. Hours, access, fees and live acceptance unknown. "
          "Item searches omit locations with only a link. Compost sites have no per-site item list.")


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


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--kind", choices=KINDS, required=True)
    p.add_argument("--item", help="exact published recycling item label")
    p.add_argument("--suburb", help="exact listed suburb")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.item is not None and args.kind != "recycling":
        p.error("item lists are only available for recycling")
    for value in (args.item, args.suburb):
        if value is not None and not plain(value):
            p.error("expected a nonempty filter")
    return args


def field(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid hub attribute")
    return value.strip()


def record(row, kind):
    number = row["objectid"]
    lon, lat = row["geo_point_2d"]["lon"], row["geo_point_2d"]["lat"]
    if not (str(number).isdigit() and 152 < lon < 154 and -28 < lat < -27):
        raise ValueError("invalid hub identifier or coordinates")
    category, items, link = "Composting hub", None, None
    if kind == "recycling":
        category = field(row["category"])
        value = field(row["items_that_can_be_recycled"])
        if category == "Resource recovery centre":
            if not re.fullmatch(r"https://www\.brisbane\.qld\.gov\.au/[-a-z0-9/#]+", value):
                raise ValueError("unexpected recovery centre link")
            link = value
        elif category in ("Trial hub", "Recycling hub") and "://" not in value:
            items = [field(label) for label in value.split(",")]
        else:
            raise ValueError("unrecognised recycling listing")
    return dict(name=field(row["name"]), category=category, location=field(row["location"]),
                suburb=field(row["suburb"]), listed_items=items, item_information_url=link,
                longitude=lon, latitude=lat, objectid=str(number))


def matches(row, args):
    if args.suburb and plain(args.suburb) != plain(row["suburb"]):
        return False
    if args.item and plain(args.item) not in map(plain, row["listed_items"] or []):
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["longitude"] <= e and s <= row["latitude"] <= n
    return True


def fetch(url):
    return nzfetch.fetch_json(url, timeout=12, allowed_hosts=[HOST], max_bytes=500000)


def lookup(args, url):
    metadata = fetch(url)["metas"]
    count = metadata["default"]["records_count"]
    updated = date.fromisoformat(metadata["custom"]["last-updated-custom"])
    due = date.fromisoformat(metadata["custom"]["update-due-custom"])
    today = datetime.now(timezone(timedelta(hours=10))).date()
    if updated > today or due < updated:
        raise ValueError("council inventory overdue or future dated")
    data = fetch(url + "/records?limit=100&order_by=objectid")
    rows = data["results"]
    if (type(count) is not int or not 1 <= count <= 100 or count != data["total_count"]
            or not isinstance(rows, list) or len(rows) != count):
        raise ValueError("incomplete or changing hub inventory")
    hubs = [record(row, args.kind) for row in rows]
    if len({r["objectid"] for r in hubs}) != count:
        raise ValueError("duplicate hub ID")
    link_only = sum(bool(r["item_information_url"]) for r in hubs)
    selected = [r for r in hubs if matches(r, args)]
    if not selected:
        message = "no matching listing, check spelling or map bounds"
        if args.item:
            labels = sorted({item for r in hubs for item in r["listed_items"] or []})
            message += f". {link_only} link-only sites in directory excluded. Item labels include " + ", ".join(labels)
        raise InvalidInput(message)
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(total_count=len(selected), returned=len(selected), kind=args.kind, inventory_count=count,
                directory_link_only_count=link_only, paging_finished=True, warning=NOTICE, update_due=due.isoformat())
    if today > due:
        meta["warning"] += " Stale directory. Council update overdue."
    if args.format == "geojson":
        selected = [dict(type="Feature", properties=r, geometry=dict(type="Point",
                    coordinates=[r["longitude"], r["latitude"]])) for r in selected]
    return selected, meta


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']}\n{meta['warning']}")
    print(f"All {len(rows)} matches from {meta['inventory_count']} listings | "
          f"{meta['directory_link_only_count']} link-only listings in directory")
    for r in rows:
        print(f"{r['name']} | {r['category']} | {r['location']} | listed suburb {r['suburb']}")
        if r["listed_items"]:
            print("  " + ", ".join(r["listed_items"]))
        if r["item_information_url"]:
            print("  Item list unknown |", r["item_information_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv or any(arg.split("=")[0] == "--format" for arg in argv)
    url = API + KINDS["recycling"]
    try:
        args = arguments(argv)
        url = API + KINDS[args.kind]
        rows, meta = lookup(args, url)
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
    if args.format == "geojson":
        print(json.dumps(geojson_envelope(rows, meta)))
    elif machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
