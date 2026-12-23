#!/usr/bin/env python3
"""Find Queensland traffic webcam links by road, place, postcode or region."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "QLD Traffic"
HOST = "queensland.opendatasoft.com"
DATASET = "live-traffic-cameras-gold-coast"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
SCOPE = ("Directory only. Image availability and capture time unknown. View and direction "
         "can disagree. Coordinates approximate.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of the view label or place title")
    parser.add_argument("--region", help="exact source region, e.g. South Coast")
    parser.add_argument("--postcode", help="four digits")
    parser.add_argument("--limit", type=int, default=20, help="1–500")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 500:
        raise InputError("use a limit of 1–500")
    if any(v is not None and not v.strip() for v in (args.search, args.region)):
        raise InputError("filters cannot be blank")
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("use a four-digit postcode")
    return args


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("directory date missing offset")
    return dt.astimezone(timezone.utc)


def record(item, processed):
    row = {}
    for key in ("id", "title", "view", "direction", "region", "postcode", "href", "dataset_published_date"):
        value = item[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing camera {key}")
        row[key] = value.strip()
    if not re.fullmatch("[0-9]+", row["id"]) or not re.fullmatch("[0-9]{4}", row["postcode"]):
        raise ValueError("invalid camera ID or postcode")
    if (not re.fullmatch(r"https://cameras\.qldtraffic\.qld\.gov\.au/[A-Za-z0-9._/-]+\.jpg", row["href"])
            or ".." in row["href"]):
        raise ValueError("unrecognised camera link")
    if abs(instant(row["dataset_published_date"]) - processed) > timedelta(minutes=1):
        raise ValueError("camera publication date differs from catalogue processing time")
    x, y = item["geo_point_2d"]["lon"], item["geo_point_2d"]["lat"]
    if any(type(v) not in (int, float) for v in (x, y)) or not (137 <= x <= 155 and -30 <= y <= -9):
        raise ValueError("invalid Queensland point")
    row["point"] = [x, y]
    return row


def matches(row, args):
    if args.search and not any(args.search.strip().casefold() in row[k].casefold() for k in ("title", "view")):
        return False
    if args.region and args.region.strip().casefold() != row["region"].casefold():
        return False
    if args.postcode and args.postcode != row["postcode"]:
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["point"][0] <= e and s <= row["point"][1] <= n
    return True


def search(args):
    opts = dict(allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
    catalogue = nzfetch.fetch_json(URL, **opts)
    info = catalogue["metas"]["default"]
    if catalogue["dataset_id"] != DATASET or info["publisher"] != OWNER or info["license"] != "CC BY 4.0":
        raise ValueError("unexpected camera dataset or licence")
    processed = instant(info["data_processed"])
    age = datetime.now(timezone.utc) - processed
    if age < -timedelta(minutes=5) or age > timedelta(hours=24):
        raise ValueError("camera directory timestamp in future or over 24 hours old")
    data = nzfetch.fetch_json(URL + "/exports/json?order_by=id", **opts)
    if (not isinstance(data, list) or not data or type(info["records_count"]) is not int
            or len(data) != info["records_count"]):
        raise ValueError("empty or incomplete camera export")
    rows = [record(item, processed) for item in data]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate camera IDs")
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: int(r["id"]))
    if not found:
        raise InputError("No matching traffic camera in this directory")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 (directory)", latest_data=processed.isoformat())
    meta.update(source_count=len(data), paging_complete=True, scope=SCOPE, total_matches=len(found),
                returned=min(args.limit, len(found)), truncated=args.limit < len(found))
    page = found[:args.limit]
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", id=r["id"], properties=r,
                                      geometry=dict(type="Point", coordinates=r["point"])) for r in page], meta)
    return result_envelope(page, meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 directory · {URL}")
    print(f"Directory processed {m['latest_data']} · retrieved {m['retrieved_at']}")
    print(f"{m['returned']} of {m['total_matches']} matches. Full export read. {SCOPE}")
    for r in result["results"]:
        print("#{id} {title} {postcode} · {region} · direction field: {direction}".format(**r))
        print("  View:", r["view"])
        print(" ", r["href"])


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
        message, retry = f"QLD webcam request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, OverflowError) as exc:
        code, message = 6, f"invalid QLD webcam response: {exc}"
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
