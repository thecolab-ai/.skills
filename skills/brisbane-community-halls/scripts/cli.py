#!/usr/bin/env python3
"""Find Brisbane City Council halls by room capacity, location and facilities."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from provenance import error_envelope, geojson_envelope, parse_bbox, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/community-halls"
OWNER = "Brisbane City Council"
FIELDS = ("community_hall_name", "location", "hireable_hours", "rooms_seating_capacity",
          "rooms_standing_capacity", "stage", "on_premise_disability_parking",
          "disability_accessible_toilet", "baby_change", "hearing_loop", "travel_inside_facility")
ROOMS = ("rooms_tables", "rooms_audio_visual_equipment", "rooms_kitchen_or_kitchenette",
         "rooms_air_conditioning", "rooms_piano")
DETAILS = (*ROOMS, "stage_access", "path_from_on_premise_disability_park", "parking_notes",
           "facilities_notes", "parties_loud_noise", "weekend_function", "summary")
NOTICE = ("Annual directory snapshot, possibly stale. Council update and coverage dates can conflict. "
          "Current availability unknown. Hire times use Brisbane AEST (UTC+10). "
          "Read all room fields together. Some capacities appear under equipment headings. Blank fields are unknown.")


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


def contains(query, value):
    text = plain(value)
    if query in text:
        return True
    # Expand initials in the directory (C.J. in the name, CJ in the address).
    # Joining query letters could merge fragments of ordinary words.
    compact = " ".join(query.replace(".", "").split())
    spaced = re.sub(r"\b([A-Z])\.?([A-Z])\.?(?!\w)", r"\1 \2", value)
    return bool(compact) and (compact in text.replace(".", "") or compact in plain(spaced))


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
    if args.search is not None:
        args.search = plain(args.search)
        if not args.search:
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
    for key in DETAILS:
        value = row.get(key)
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"invalid {key}")
        item[key] = value
    # Centenary spreads five rooms across seating, tables and equipment.
    pattern = r"\bseating capacity,?\s*([1-9][0-9]*) people\b"
    seats = []
    for room in item["rooms_seating_capacity"].strip().rstrip(";").split(";"):
        values = re.findall(pattern, room, re.I)
        if len(values) != 1 or room.lower().count("seating capacity") != 1:
            raise ValueError("unrecognised room seating capacity")
        seats.append(int(values[0]))
    for key in ROOMS:
        seats.extend(int(n) for n in re.findall(pattern, item[key] or "", re.I))
    lon, lat = row["geolocation"]["lon"], row["geolocation"]["lat"]
    if not (152 < lon < 154 and -28 < lat < -27):
        raise ValueError("invalid hall point")
    return dict(item, largest_room_seats=max(seats), longitude=lon, latitude=lat)


def matches(row, args):
    if args.search and not any(contains(args.search, row[key])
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
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         timeout=12, allowed_hosts=[HOST], max_bytes=500000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and "metas" in data:
        if (data.get("dataset_id") != requested.path.rsplit("/", 1)[-1] or data.get("data_visible") is False
                or "error" in data or "errors" in data):
            raise ValueError("Unexpected council dataset metadata")
    return data


def lookup(args):
    metadata = fetch(URL)["metas"]
    count = metadata["default"]["records_count"]
    updated = date.fromisoformat(metadata["custom"]["last-updated-custom"])
    due = date.fromisoformat(metadata["custom"]["update-due-custom"])
    age = (datetime.now(timezone(timedelta(hours=10))).date() - updated).days
    if age < 0:
        raise ValueError("annual directory over a year old or future dated")
    columns = ",".join((*FIELDS, *DETAILS, "geolocation"))
    data = fetch(URL + "/records?limit=100&order_by=community_hall_name&select=" + columns)
    rows = data["results"]
    if set(data) != {"total_count", "results"}:
        raise ValueError("Unrecognised council response")
    if (type(count) is not int or not 0 <= count <= 100 or type(data["total_count"]) is not int or count != data["total_count"]
            or not isinstance(rows, list) or len(rows) != count):
        raise ValueError("incomplete or changing hall inventory")
    halls, skipped, seen = [], [], set()
    for i, row in enumerate(rows, 1):
        try:
            hall = record(row)
            if hall["community_hall_name"] in seen:
                raise ValueError("duplicate hall name")
            seen.add(hall["community_hall_name"])
            if matches(hall, args):
                halls.append(hall)
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
            label = row.get("community_hall_name") if isinstance(row, dict) else None
            name = label if isinstance(label, str) and label.strip() else "unnamed"
            skipped.append(f"row {i} ({name}) - {exc}")
    if skipped and not halls:
        raise ValueError(f"Skipped {len(skipped)} invalid records: " + " | ".join(skipped))
    if count and not halls:
        raise InvalidInput("no listed halls match, check spelling or broaden filters")
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(total_count=len(halls), inventory_count=count, paging_finished=True,
                update_due=due.isoformat(), warning=NOTICE)
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped, partial=True)
        meta["warning"] += f" Skipped {len(skipped)} invalid records: " + " | ".join(skipped)
    if not count:
        meta["warning"] += " No halls listed. Check availability with council."
    if age > 366:
        meta["warning"] += " Stale directory. Last update over a year ago."
    if args.format == "geojson":
        halls = [dict(type="Feature", properties=r, geometry=dict(type="Point",
                 coordinates=[r["longitude"], r["latitude"]])) for r in halls]
    return halls, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | updated {meta['latest_data']} | update due {meta['update_due']}\n{meta['warning']}")
    print(f"{len(rows)} matches in {meta['inventory_count']} listings")
    for r in rows:
        print(f"\n{r['community_hall_name']} | {r['location']} | {r['longitude']}, {r['latitude']} (lon, lat)")
        for key in (*FIELDS[2:], *DETAILS):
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
