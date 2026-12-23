#!/usr/bin/env python3
"""Read Access Canberra traffic camera site records, including decommissioned sites."""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Access Canberra, ACT Government"
HOST = "www.data.act.gov.au"
DATASET = "426s-vdu4"
URL = f"https://{HOST}/Transport/Traffic-speed-camera-locations/{DATASET}"
TYPES = {"mobile": "MOBILE SPEED CAMERA", "fixed": "FIXED ONLY SPEED CAMERA",
         "red-light": "RED LIGHT AND SPEED CAMERA", "point-to-point": "POINT TO POINT CAMERA"}
FIELDS = ("camera_type", "camera_location_code", "location_code", "location_description",
          "latitude", "longitude", "decommissioned_camera_date")
SCOPE = ("Register rows can repeat. Includes retired sites. A missing decommission date "
         "does not confirm operation. No live deployments.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--street", help="substring of the location description")
    parser.add_argument("--code", help="exact camera location code including leading zeroes")
    parser.add_argument("--type", choices=TYPES)
    parser.add_argument("--limit", type=int, default=20, help="1–5000 register rows")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 5000 or any(v is not None and not v.strip() for v in (args.street, args.code)):
        raise InputError("use nonblank filters and a limit of 1–5000")
    return args


def record(source):
    row = {}
    for key in FIELDS:
        value = source.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"invalid {key}")
        row[key] = value.strip() if value else None
    if row["camera_type"] not in TYPES.values() or not row["camera_location_code"]:
        raise ValueError("unknown camera type or missing camera code")
    if row["decommissioned_camera_date"]:
        retired = datetime.strptime(row["decommissioned_camera_date"], "%Y-%m-%dT00:00:00.000")
        row["decommissioned_camera_date"] = retired.date().isoformat()
    lat, lon = row.pop("latitude"), row.pop("longitude")
    row["point"] = None
    row["point_quality"] = "missing"
    if lat and lon:
        x, y = float(lon), float(lat)
        # Loose Canberra bounds catch misplaced decimals and outlying coordinates.
        if 148.7 <= x <= 149.41 and -36 <= y <= -35:
            row["point"] = [x, y]
            row["point_quality"] = "source"
        else:
            row["point_quality"] = "outside Canberra bounds"
    return row


def matches(row, args):
    if args.type and TYPES[args.type] != row["camera_type"]:
        return False
    if args.code and args.code.strip().casefold() != row["camera_location_code"].casefold():
        return False
    if args.street and args.street.strip().casefold() not in (row["location_description"] or "").casefold():
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return row["point"] is not None and w <= row["point"][0] <= e and s <= row["point"][1] <= n
    return True


def feature(row):
    geometry = dict(type="Point", coordinates=row["point"]) if row["point"] else None
    return dict(type="Feature", geometry=geometry, properties=row)


def search(args):
    opts = dict(allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
    view = nzfetch.fetch_json(f"https://{HOST}/api/views/{DATASET}", **opts)
    if view["id"] != DATASET or type(view["rowsUpdatedAt"]) is not int:
        raise ValueError("missing register update")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    age = datetime.now(timezone.utc) - updated
    if age.total_seconds() < -300 or updated.year < 2016:
        raise ValueError("unexpected register date")
    columns = {c["fieldName"]: c for c in view["columns"]}
    time.sleep(1)  # Portal crawl delay
    data = nzfetch.fetch_json(f"https://{HOST}/resource/{DATASET}.json?$limit=5000", **opts)
    if not isinstance(data, list) or not data or len(data) >= 5000 or any(not isinstance(r, dict) for r in data):
        raise ValueError("empty, malformed or potentially truncated register")
    for key in FIELDS:
        stats = columns[key]["cachedContents"]
        if int(stats["count"]) != len(data) or int(stats["non_null"]) != sum(r.get(key) is not None for r in data):
            raise ValueError(f"incomplete register or changed {key} totals")
    rows = [record(r) for r in data if r]
    if not rows:
        raise ValueError("no camera records")
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: r["camera_location_code"])
    if not found:
        raise InputError("No matching register rows. Some sites lack a usable point or description.")
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(source_count=len(data), blank_rows=len(data) - len(rows), paging_complete=True,
                register_missing_points=sum(r["point"] is None for r in rows),
                register_missing_descriptions=sum(not r["location_description"] for r in rows),
                total_matches=len(found), returned=min(args.limit, len(found)),
                truncated=args.limit < len(found), update_older_than_30_days=age.days >= 30, scope=SCOPE)
    if args.format == "geojson":
        return geojson_envelope([feature(r) for r in found[:args.limit]], meta)
    return result_envelope(found[:args.limit], meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {URL}")
    print(f"Register updated {m['latest_data']} · retrieved {m['retrieved_at']}")
    if m["update_older_than_30_days"]:
        print("Register update at least 30 days old.")
    print(f"{m['returned']} of {m['total_matches']} matches. Full register read. {SCOPE}")
    print("Register gaps: {blank_rows} blank rows, {register_missing_points} missing or suspect points, "
          "{register_missing_descriptions} missing descriptions.".format(**m))
    for row in result["results"]:
        print(f"{row['camera_location_code']} · {row['camera_type']} · {row['location_description'] or 'unknown'}")
        print("  Decommission date:", row["decommissioned_camera_date"] or "not supplied")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    retry = None
    try:
        result = search(arguments(argv))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"ACT camera register request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, OSError, OverflowError) as exc:
        code, message = 6, f"invalid ACT camera register response: {exc}"
    else:
        if machine:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
