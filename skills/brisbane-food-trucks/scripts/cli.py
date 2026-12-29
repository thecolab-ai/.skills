#!/usr/bin/env python3
"""Search Brisbane City Council premium site food truck and coffee cart bookings."""
import argparse
from collections import Counter, defaultdict
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

DATASET = "bne-food-trucks-bookings"
SOURCE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/" + DATASET
EXPORT = SOURCE + "/exports/json"
PUBLISHER = "Brisbane City Council"
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Council premium sites only. Booking slots in Brisbane time (AEST, UTC+10), "
          "including earlier slots on a selected day. Trading and cancellations are unconfirmed. "
          "Missing categories are unknown. Dietary labels are as listed, with no safety verification.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != requested.hostname
            or actual.port not in (None, 443) or actual.username is not None):
        raise ValueError("Unexpected response origin")
    if (actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source path or query")
    return body


def fetch_json(url, **options):
    body = checked_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict):
        links = data.get("links")
        more = (isinstance(links, dict) and links.get("next")) or (
            isinstance(links, list) and any(isinstance(link, dict) and link.get("rel") == "next" for link in links)
        )
        if ("error" in data or data.get("errors") or data.get("next") or more
                or data.get("data_visible", True) is not True or data.get("success") is False):
            raise ValueError("Council returned an error, hidden data or an incomplete page")
    return data


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def metadata(data, now):
    if data["dataset_id"] != DATASET:
        raise ValueError("unexpected booking dataset")
    default, custom = data["metas"]["default"], data["metas"]["custom"]
    count = default["records_count"]
    if type(count) is not int or count < 0 or default["license"] != "CC BY 4.0":
        raise ValueError("missing record count or changed licence")
    updated = date.fromisoformat(custom["last-updated-custom"])
    processed = datetime.fromisoformat(default["data_processed"].replace("Z", "+00:00"))
    if (custom["update-frequency-custom"] != "daily" or not processed.tzinfo
            or processed > now or updated > now.date()):
        raise ValueError(f"stale or unexpected daily snapshot (updated {updated}, processed {processed})")
    return count, updated, processed


def booking(row):
    if row["type"] != "Booking" or row["state"] != "QLD":
        raise ValueError("unexpected booking type or state")
    item = {}
    for key in ("vehicle_name", "vehicle_id", "location_id", "street", "suburb", "postcode",
                "booking_date", "start", "finish", "street2"):
        value = row[key]
        if isinstance(value, str) and value.strip():
            item[key] = value.strip()
        elif value is None and key == "street2":
            item[key] = None
        else:
            raise ValueError(f"invalid {key}")
    if date.fromisoformat(item["booking_date"]).isoformat() != item["booking_date"]:
        raise ValueError("invalid booking date")
    for key in ("start", "finish"):
        if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", item[key]):
            raise ValueError("invalid booking time")
    if item["start"] >= item["finish"]:
        raise ValueError("ambiguous booking interval")
    for field in ("category", "dietary_category"):
        labels = row[field] if field == "category" else row.get(field)
        if labels is not None and (not isinstance(labels, list) or not labels
                                   or not all(isinstance(v, str) and v.strip() for v in labels)):
            raise ValueError(f"unexpected {field}")
        item[field] = labels
    lon, lat = row["longitude"], row["latitude"]
    if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int))
            and 152 < lon < 154 and -28.5 < lat < -26.5):
        raise ValueError("invalid Brisbane coordinates")
    item.update(longitude=lon, latitude=lat)
    return item


def parse_bookings(rows, count, dietary):
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError(f"incomplete export, expected {count} bookings")
    # A row with broken non-key fields can still identify a duplicate.
    fields = ("vehicle_id", "location_id", "booking_date", "start", "finish")
    keys = Counter(tuple(row[k].strip() for k in fields) for row in rows
                   if isinstance(row, dict) and all(isinstance(row.get(k), str) for k in fields))
    bookings, skipped = [], []
    by_vehicle_day = defaultdict(list)
    for pos, row in enumerate(rows, 1):
        try:
            item = booking(row)
            if keys[tuple(item[k] for k in fields)] > 1:
                raise ValueError("duplicate booking")
            if dietary and "dietary_category" not in row:
                raise ValueError("missing dietary_category field")
        except (KeyError, TypeError, ValueError) as exc:
            name = row.get("vehicle_name") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, vehicle_name=name if isinstance(name, str) else None, reason=str(exc)))
            continue
        # A suburb or map filter can hide a simultaneous listing elsewhere.
        group = by_vehicle_day[item["vehicle_id"], item["booking_date"]]
        item["overlapping_location"] = False
        for other in group:
            if (other["location_id"] != item["location_id"] and other["start"] < item["finish"]
                    and item["start"] < other["finish"]):
                item["overlapping_location"] = other["overlapping_location"] = True
        group.append(item)
        bookings.append(item)
    return bookings, skipped


def category_matches(query, labels):
    for label in labels or []:
        parts = [plain(part) for part in label.split("/")]
        if query in parts or query == "/".join(parts):
            return True
    return False


def search(args):
    now = datetime.now(AEST)
    today = now.date()
    day = {"today": today, "tomorrow": today + timedelta(days=1)}.get(args.date)
    if args.date is not None and day is None:
        try:
            day = date.fromisoformat(args.date)
        except ValueError:
            raise InputError("use --date today, tomorrow or YYYY-MM-DD")
        if day < today or day.isoformat() != args.date:
            raise InputError("use today's date or later, YYYY-MM-DD")
    if args.category is not None:
        args.category = "/".join(plain(part) for part in args.category.split("/"))
        if not all(args.category.split("/")):
            raise InputError("use a food category")
    if any(x is not None and not plain(x) for x in (args.suburb, args.vehicle, args.dietary)):
        raise InputError("filters must not be blank")
    if not 1 <= args.limit <= 1000:
        raise InputError("--limit must be 1 to 1000")
    options = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=2_000_000)
    info = fetch_json(SOURCE, **options)
    count, updated, processed = metadata(info, now)
    slots, skipped = parse_bookings(fetch_json(EXPORT, **options), count, args.dietary)
    last = max((s["booking_date"] for s in slots), default=None)
    if not skipped and last and last < today.isoformat():
        raise ValueError("no current or upcoming dates in export")
    matches = []
    for slot in slots:
        if slot["booking_date"] < today.isoformat() or (day and slot["booking_date"] != day.isoformat()):
            continue
        if args.suburb and plain(args.suburb) != plain(slot["suburb"]):
            continue
        if args.vehicle and plain(args.vehicle) not in plain(slot["vehicle_name"]):
            continue
        if args.category and not category_matches(args.category, slot["category"]):
            continue
        if args.dietary and plain(args.dietary) not in [plain(v) for v in slot["dietary_category"] or []]:
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= slot["longitude"] <= east and south <= slot["latitude"] <= north):
                continue
        matches.append(slot)
    if slots and not matches and not skipped:
        raise InputError(f"no bookings listed for these filters (last listed date {last})")
    matches.sort(key=lambda s: (s["booking_date"], s["start"], s["vehicle_name"], s["suburb"]))
    kept = matches[:args.limit]
    meta = provenance(EXPORT, PUBLISHER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(processed_at=processed.isoformat(), source_records=count, last_listed_date=last,
                from_date=(day or today).isoformat(), matched=len(matches), returned=len(kept),
                complete=not skipped and len(matches) == len(kept), caveat=CAVEAT,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if skipped:
        gaps = ", ".join(f"row {g['row']} ({g['vehicle_name'] or 'unknown vehicle'})" for g in skipped)
        meta["caveat"] += f" Partial export. Skipped {len(skipped)} bookings at {gaps}."
        if not matches:
            return error_envelope(6, "No verified matches. " + meta["caveat"], meta)
    if any(slot["overlapping_location"] for slot in kept):
        meta["caveat"] += " Council lists the same vehicle ID at overlapping times at different locations."
    if not slots:
        meta["caveat"] += " No bookings listed. Attendance unknown."
    if now - processed > timedelta(hours=36) or (today - updated).days > 2:
        meta["caveat"] += " Stale council snapshot. Current details unknown."
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["longitude"], s["latitude"]]}}
                                 for s in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['returned']} of {meta['matched']} matching bookings | updated {meta['latest_data']}")
    print(f"{EXPORT} (retrieved {meta['retrieved_at']})")
    print(meta["caveat"])
    print("Processed", meta["processed_at"], "| Last listed date", meta["last_listed_date"] or "unknown")
    for slot in payload["results"]:
        print(f"\n{slot['booking_date']} {slot['start']}–{slot['finish']} | {slot['vehicle_name']}")
        print(", ".join(slot[k] for k in ("street", "street2", "suburb", "postcode") if slot[k]))
        print("Category:", ", ".join(slot["category"] or []) or "unknown")
        print("Dietary labels:", ", ".join(slot["dietary_category"] or []) or "unknown")
        if slot["overlapping_location"]:
            print("Also listed at another location during this slot.")
        print(f"Latitude {slot['latitude']}  Longitude {slot['longitude']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("search")
    cmd.add_argument("--date", help="today, tomorrow or YYYY-MM-DD in AEST, default today onwards")
    cmd.add_argument("--suburb", help="exact suburb")
    cmd.add_argument("--vehicle", help="part of vehicle name")
    cmd.add_argument("--category", help="food label or a slash-separated part, e.g. Gelato")
    cmd.add_argument("--dietary", help="exact published dietary label, e.g. Gluten Free")
    cmd.add_argument("--limit", type=int, default=10)
    cmd.add_argument("--json", action="store_true")
    add_spatial_arguments(cmd)
    machine = any(arg in ("--json", "--format") or arg.startswith("--format=") for arg in argv)
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if "error" in payload and not machine:
            print(payload["error"]["message"], file=sys.stderr)
        elif machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return payload.get("error", {}).get("code", 0)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"booking data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
