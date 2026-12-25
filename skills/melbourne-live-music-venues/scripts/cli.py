#!/usr/bin/env python3
"""Read the City of Melbourne live music venue directory snapshot."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
API = "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/live-music-venues"
EXPORT = API + "/exports/json"
NOTE = ("City of Melbourne municipal directory snapshot. The council lists a two-year update cycle. "
        "Current operation, website validity and performances are unknown. Missing fields mean unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(value):
    return plain(value)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Part of a venue name or address")
    parser.add_argument("--type", help="Exact space type")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    for value in (args.type, args.search):
        if value is not None and not fold(value):
            raise Invalid("Supply non-empty venue filters")
    return args


def parse(data, count):
    if not isinstance(data, list) or type(count) is not int or count < 0 or len(data) != count:
        raise ValueError("Empty or incomplete venue export")
    rows, skipped = [], []
    for pos, raw in enumerate(data, 1):
        try:
            row = {}
            for key in ("venue_name", "venue_address", "space_type", "website"):
                value = raw[key]
                if value is not None and (not isinstance(value, str) or "\ufffd" in value):
                    raise ValueError
                row[key] = (value or "").strip() or None
            if not row["venue_name"] or not row["venue_address"]:
                raise ValueError
            if row["website"]:
                link = urlsplit(row["website"])
                if link.scheme not in ("http", "https") or not link.hostname or link.username is not None:
                    raise ValueError
            lon, lat = raw["lon"], raw["lat"]
            if (type(lon) not in (int, float) or type(lat) not in (int, float)
                    or not 144 < lon < 146 or not -39 < lat < -37
                    or raw["geolocation"] != {"lon": lon, "lat": lat}):
                raise ValueError
            rows.append(dict(row, lon=lon, lat=lat))
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
    if data and not rows:
        raise ValueError("No verifiable venues")
    return rows, skipped


def matches(row, args):
    if args.type and plain(args.type) != plain((row["space_type"] or "")):
        return False
    if args.search and not any(fold(args.search) in fold(row[k])
                               for k in ("venue_name", "venue_address")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= row["lon"] <= east and south <= row["lat"] <= north
    return True


def get(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def read(argv):
    meta = provenance(EXPORT, "City of Melbourne", licence="CC BY 4.0")
    try:
        args = arguments(argv)
        info = get(API)
        if info["dataset_id"] != "live-music-venues":
            raise ValueError("Wrong venue dataset")
        source = info["metas"]["default"]
        stamp = source["modified"]
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|\+00:00)", stamp):
            raise ValueError("Unrecognised directory timestamp")
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        age = datetime.now(timezone.utc) - updated
        if age < timedelta(0):
            raise ValueError("Future directory timestamp")
        rows, skipped = parse(get(EXPORT), source["records_count"])
        found = [row for row in rows if matches(row, args)]
        stale = age > timedelta(days=731)
        unknown = sum(row["space_type"] is None for row in rows)
        meta.update(metadata_url=API, latest_data=stamp, total=source["records_count"], returned=len(found),
                    skipped_count=len(skipped), skipped_positions=skipped, paging_complete=True,
                    unknown_types=unknown, over_two_years_old=stale, note=NOTE,
                    partial=bool(skipped or stale or (args.type and unknown)))
        if not rows:
            meta["note"] += " No venues listed. Current venues and events are unknown."
        elif not found and skipped:
            raise ValueError(f"no match, but {len(skipped)} listed venues could not be read")
        elif not found:
            raise Invalid("No matching verified venue in the directory. Check the name, space type or map bounds.")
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
        return error_envelope(6, f"Cannot verify venue directory: {exc}", meta)


if __name__ == "__main__":
    data = read(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
