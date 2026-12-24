#!/usr/bin/env python3
"""Find Brisbane City Council disability permit parking signs."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

DATASET = "disability-permit-parking-locations"
SOURCE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/" + DATASET
EXPORT = SOURCE + "/exports/json"
PUBLISHER = "Brisbane City Council"
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Sign assets only. No bay count, live vacancies or permission to park. "
          "Other signs may apply. Times are Brisbane local (AEST, UTC+10). "
          "Missing or incomplete restrictions are unknown. Check signage on site.")
FIELDS = {
    "asset_id": "assetid", "street": "street", "suburb": "suburb", "direction": "signdirection",
    "sign_status": "assetlifecycle", "sign_code": "bccallocationcode",
    "days_and_times": "parkingrestrictiondaysandtimes", "additional_text": "parkingrestrictiondescription",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def metadata(data, today):
    if data["dataset_id"] != DATASET:
        raise ValueError("unexpected parking dataset")
    default, custom = data["metas"]["default"], data["metas"]["custom"]
    count = default["records_count"]
    if type(count) is not int or count < 1 or default["license"] != "CC BY 4.0":
        raise ValueError("missing record count or changed licence")
    updated = date.fromisoformat(custom["last-updated-custom"])
    due = date.fromisoformat(custom["update-due-custom"])
    if updated > today or due < updated:
        raise ValueError(f"stale or unexpected monthly snapshot (updated {updated}, due {due})")
    return count, updated, due


def parse_signs(rows, count):
    if not isinstance(rows, list) or not rows or len(rows) != count:
        raise ValueError(f"incomplete sign export, expected {count} records")
    signs, ids = {}, set()
    for row in rows:
        if row["parking_restriction_type"] != "Accessible Parking":
            raise ValueError("unexpected restriction type")
        oid = row["objectid"]
        if not isinstance(oid, str) or not oid.isdecimal() or oid in ids:
            raise ValueError("invalid or duplicate row ID")
        ids.add(oid)
        item = {}
        for key, column in FIELDS.items():
            value = row[column]
            if value is None and key in ("additional_text", "days_and_times"):
                item[key] = None
            elif isinstance(value, str) and value.strip():
                item[key] = value.strip()
            else:
                raise ValueError(f"missing or invalid {column}")
        for key in ("signtemporary", "relatedsigns", "multisignsegment"):
            if row[key] not in (0, 1):
                raise ValueError(f"unexpected {key} value")
            item[key] = row[key]
        lon, lat = row["longitude"], row["latitude"]
        if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int))
                and 152 < lon < 154 and -28.5 < lat < -26.5):
            raise ValueError("invalid Brisbane coordinates")
        item.update(longitude=lon, latitude=lat)
        # Multiple rows can describe one asset. Never silently pick one version.
        sign, row_ids = signs.setdefault(item["asset_id"], (item, []))
        if sign != item:
            raise ValueError("inconsistent records for the same sign")
        row_ids.append(oid)
    return [dict(sign, row_ids=ids) for sign, ids in signs.values()]


def search(args):
    if not any((args.street, args.suburb, args.bbox)) or any(
            x is not None and not plain(x) for x in (args.street, args.suburb)):
        raise InputError("provide a non-empty --street, --suburb or --bbox")
    if not 1 <= args.limit <= 1000:
        raise InputError("--limit must be 1 to 1000")
    options = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=2_000_000)
    info = nzfetch.fetch_json(SOURCE, **options)
    today = datetime.now(AEST).date()
    count, updated, due = metadata(info, today)
    signs = parse_signs(nzfetch.fetch_json(EXPORT, **options), count)
    matches = []
    for sign in signs:
        if args.street and plain(args.street) not in plain(sign["street"]):
            continue
        if args.suburb and plain(args.suburb) != plain(sign["suburb"]):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= sign["longitude"] <= east and south <= sign["latitude"] <= north):
                continue
        matches.append(sign)
    if not matches:
        raise InputError("no matching signs in the council dataset for these filters")
    matches.sort(key=lambda s: (s["suburb"], s["street"], s["asset_id"]))
    kept = matches[:args.limit]
    meta = provenance(EXPORT, PUBLISHER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(update_due=due.isoformat(), source_records=count, distinct_signs=len(signs),
                matched=len(matches), returned=len(kept), complete=len(matches) == len(kept), caveat=CAVEAT)
    if today > due or (due - updated).days > 45:
        meta["caveat"] += " Stale council snapshot. Current details unknown."
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["longitude"], s["latitude"]]}}
                                 for s in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['returned']} of {meta['matched']} matching signs | updated {meta['latest_data']}")
    print(f"{EXPORT} (retrieved {meta['retrieved_at']})")
    print(meta["caveat"])
    for sign in payload["results"]:
        print(f"\n{sign['street']}, {sign['suburb']} | {sign['asset_id']} | {sign['sign_status']}")
        print(f"Latitude {sign['latitude']}  Longitude {sign['longitude']}")
        print(f"Direction {sign['direction']} | Code {sign['sign_code']} | Temporary {sign['signtemporary']}")
        print("Days and times:", sign["days_and_times"] or "unknown")
        print("Additional sign text:", sign["additional_text"] or "unknown")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("search")
    cmd.add_argument("--street", help="part of street name")
    cmd.add_argument("--suburb", help="exact suburb")
    cmd.add_argument("--limit", type=int, default=10)
    cmd.add_argument("--json", action="store_true")
    add_spatial_arguments(cmd)
    machine = any(arg in ("--json", "--format") or arg.startswith("--format=") for arg in argv)
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"parking data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
