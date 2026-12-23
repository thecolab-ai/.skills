#!/usr/bin/env python3
"""Read the City of Ballarat parking meter inventory."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.ballarat.vic.gov.au"
API = "https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/realtime1"
EXPORT = API + "/exports/json"
NOTE = ("Council inventory only. Payment labels are quoted as listed. The Coin and/or Tap label "
        "does not confirm that both are available. Meter operation, fees and parking availability unknown.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--meter", help="Exact meter name or ID, including any leading zeros")
    parser.add_argument("--payment", help="Exact payment label, such as Tap Only")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    for value in (args.meter, args.payment):
        if value is not None and not value.strip():
            raise Invalid("Supply non-empty meter filters")
    return args


def parse(data, count):
    if not isinstance(data, list) or type(count) is not int or count < 1 or len(data) != count:
        raise ValueError("Empty or incomplete parking meter export")
    rows, skipped = [], []
    for pos, raw in enumerate(data, 1):
        try:
            name, ident, payment = raw["name"], raw["id"], raw["payment"]
            if any(not isinstance(s, str) or not s.strip() or "\ufffd" in s for s in (name, ident)):
                raise ValueError
            if payment is not None and (not isinstance(payment, str) or "\ufffd" in payment):
                raise ValueError
            point = raw["geo_point_2d"]
            lon, lat = point["lon"], point["lat"]
            geometry = raw["geo_shape"]["geometry"]
            if (type(lon) not in (int, float) or type(lat) not in (int, float)
                    or not 143 < lon < 144 or not -38 < lat < -37
                    or geometry["type"] != "Point" or geometry["coordinates"] != [lon, lat]):
                raise ValueError
            rows.append(dict(name=name.strip(), id=ident.strip(), payment=(payment or "").strip() or None,
                             lon=lon, lat=lat))
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
    if not rows:
        raise ValueError("No verifiable meters")
    return rows, skipped


def matches(row, args):
    if args.meter and args.meter.strip().casefold() not in (row["name"].casefold(), row["id"].casefold()):
        return False
    if args.payment and args.payment.strip().casefold() != (row["payment"] or "").casefold():
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["lon"] <= east and south <= row["lat"] <= north
    return True


def get(url):
    return nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)


def read(argv):
    meta = provenance(EXPORT, "City of Ballarat", licence="CC BY 3.0 Australia")
    try:
        args = arguments(argv)
        info = get(API)
        if info["dataset_id"] != "realtime1" or info["metas"]["default"]["title"] != "Parking Meters":
            raise ValueError("Wrong parking meter dataset")
        source = info["metas"]["default"]
        stamp = source["modified"]
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|\+00:00)", stamp):
            raise ValueError("Unrecognised inventory timestamp")
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        age = datetime.now(timezone.utc) - updated
        if age < timedelta(0):
            raise ValueError("Future inventory timestamp")
        rows, skipped = parse(get(EXPORT), source["records_count"])
        found = [row for row in rows if matches(row, args)]
        stale = age > timedelta(days=62)
        unknown = sum(row["payment"] is None for row in rows)
        meta.update(metadata_url=API, latest_data=stamp, total=source["records_count"], returned=len(found),
                    skipped_count=len(skipped), skipped_positions=skipped, paging_complete=True,
                    unknown_payments=unknown, over_62_days_old=stale, note=NOTE,
                    partial=bool(skipped or stale or unknown))
        if not found:
            raise Invalid("No matching verified parking meter. Check the name, ID, payment label or map bounds.")
        if args.format == "geojson":
            return geojson_envelope([
                dict(type="Feature", geometry=dict(type="Point", coordinates=[r["lon"], r["lat"]]),
                     properties={k: v for k, v in r.items() if k not in ("lon", "lat")})
                for r in found
            ], meta)
        return result_envelope(found, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify meter inventory: {exc}", meta)


if __name__ == "__main__":
    data = read(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
