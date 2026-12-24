#!/usr/bin/env python3
"""Find Brisbane City Council halls by room capacity, location and facilities."""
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
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/community-halls"
OWNER = "Brisbane City Council"
FIELDS = ("community_hall_name", "location", "hireable_hours", "rooms_seating_capacity",
          "rooms_standing_capacity", "stage", "on_premise_disability_parking",
          "disability_accessible_toilet", "baby_change", "hearing_loop", "travel_inside_facility")
NOTICE = ("Annual directory snapshot, possibly stale. Council update and coverage dates can conflict. "
          "Current availability unknown. Hire times use Brisbane AEST (UTC+10). "
          "Read both capacity fields for room details. Blank fields are unknown.")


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
    p.add_argument("--search", help="text in hall name or location")
    p.add_argument("--seats", type=int, help="minimum listed seating capacity of a single room")
    p.add_argument("--stage", action="store_true", help="venue lists a stage")
    p.add_argument("--disability-parking", action="store_true", help="listed on-premise disability parking")
    p.add_argument("--bbox", type=parse_bbox, metavar="minLon,minLat,maxLon,maxLat")
    p.add_argument("--format", choices=("json", "geojson"))
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.search is not None and not plain(args.search):
        p.error("empty search text")
    if args.seats is not None and args.seats < 1:
        p.error("seats must be a positive number")
    return args


def record(row):
    item = {key: row[key] for key in FIELDS}
    for key, value in item.items():
        if value is None and key in ("rooms_standing_capacity", "stage", "hearing_loop"):
            continue
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"invalid {key}")
        if key in ("stage", "on_premise_disability_parking", "disability_accessible_toilet", "baby_change"):
            if value not in ("Yes", "No"):
                raise ValueError(f"unrecognised {key}")
    # Centenary lists standing and seating in the same field.
    seats = []
    for room in item["rooms_seating_capacity"].strip().rstrip(";").split(";"):
        values = re.findall(r"\bseating capacity,\s*([1-9][0-9]*) people\b", room, re.I)
        if len(values) != 1 or room.lower().count("seating capacity") != 1:
            raise ValueError("unrecognised room seating capacity")
        seats.append(int(values[0]))
    lon, lat = row["geolocation"]["lon"], row["geolocation"]["lat"]
    if not (152 < lon < 154 and -28 < lat < -27):
        raise ValueError("invalid hall point")
    return dict(item, largest_room_seats=max(seats), longitude=lon, latitude=lat)


def matches(row, args):
    if args.search and not any(plain(args.search) in plain(row[key])
                               for key in ("community_hall_name", "location")):
        return False
    if args.seats and args.seats > row["largest_room_seats"]:
        return False
    if args.stage and row["stage"] != "Yes":
        return False
    if args.disability_parking and row["on_premise_disability_parking"] != "Yes":
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["longitude"] <= e and s <= row["latitude"] <= n
    return True


def fetch(url):
    return nzfetch.fetch_json(url, timeout=12, allowed_hosts=[HOST], max_bytes=500000)


def lookup(args):
    metadata = fetch(URL)["metas"]
    count = metadata["default"]["records_count"]
    updated = date.fromisoformat(metadata["custom"]["last-updated-custom"])
    due = date.fromisoformat(metadata["custom"]["update-due-custom"])
    age = (datetime.now(timezone(timedelta(hours=10))).date() - updated).days
    if age < 0:
        raise ValueError("annual directory over a year old or future dated")
    columns = ",".join((*FIELDS, "geolocation"))
    data = fetch(URL + "/records?limit=100&order_by=community_hall_name&select=" + columns)
    rows = data["results"]
    if (type(count) is not int or not 1 <= count <= 100 or count != data["total_count"]
            or not isinstance(rows, list) or len(rows) != count):
        raise ValueError("incomplete or changing hall inventory")
    halls = [record(row) for row in rows]
    if len({r["community_hall_name"] for r in halls}) != count:
        raise ValueError("duplicate hall name")
    halls = [r for r in halls if matches(r, args)]
    if not halls:
        raise InvalidInput("no listed halls match, check spelling or broaden filters")
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(total_count=len(halls), inventory_count=count, paging_finished=True,
                update_due=due.isoformat(), warning=NOTICE)
    if age > 366:
        meta["warning"] += " Stale directory. Last update over a year ago."
    if args.format == "geojson":
        halls = [dict(type="Feature", properties=r, geometry=dict(type="Point",
                 coordinates=[r["longitude"], r["latitude"]])) for r in halls]
    return halls, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']} | update due {meta['update_due']}\n{meta['warning']}")
    print(f"All {len(rows)} matches in {meta['inventory_count']} listings")
    for r in rows:
        print(f"\n{r['community_hall_name']} | {r['location']} | {r['longitude']}, {r['latitude']} (lon, lat)")
        for key in FIELDS[2:]:
            print(key.replace("_", " ").capitalize(), "-", r[key] or "unknown")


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
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid directory data: "}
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
