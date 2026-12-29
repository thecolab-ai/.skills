#!/usr/bin/env python3
"""Read Transport for NSW location facilities and accessibility labels."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
CATALOGUE = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=public-transport-location-facilities-and-operators"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/25f006fd-d0fb-4a8e-bfda-7ea4033c1aeb/resource/e9d94351-f22d-46ea-b64d-10e7e238368a/download/locationfacilitydata.csv"
COLUMNS = ("LOCATION_NAME TSN LATITUDE LONGITUDE EFA_ID PHONE ADDRESS FACILITIES "
           "ACCESSIBILITY TRANSPORT_MODE MORNING_PEAK AFTERNOON_PEAK SHORT_PLATFORM").split()
NOTE = ("Published labels only. Site check dates and current conditions unknown. "
        "No guarantee of accessibility, working lifts or available spaces. Omissions are unknown.")


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(value):
    return re.sub(r"[\W_]+", " ", plain(value)).strip()


def labels(text, separator="|"):
    return [s.strip() for s in text.split(separator) if s.strip()] or None


def select(body, args, meta):
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != COLUMNS:
        raise ValueError("Changed facilities columns")
    records = list(reader)
    ids = Counter(r[1] for r in records if len(r) > 1)
    rows, warnings = [], []
    skipped = 0
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    for index, record in enumerate(records, 2):
        try:
            name, tsn, lat, lon, _, _, address, facilities, access, modes, morning, afternoon, short = record
            lat, lon = float(lat), float(lon)
            if (not name.strip() or not tsn.isdigit() or ids[tsn] != 1
                    or not (-45 < lat < -10 and 110 < lon < 155)):
                raise ValueError("Invalid location or repeated TSN")
        except ValueError:
            warnings.append(f"Skipped invalid or duplicate location at row {index} ({record[0] if record else 'unnamed'})")
            skipped += 1
            continue
        flag = {"True": True, "False": False}.get(short)
        for field, value in (("short platform", flag), ("accessibility", labels(access)), ("mode", labels(modes, ","))):
            if value is None:
                warnings.append(f"{name} ({tsn}): {field} unknown")
        if args.query and not (tsn == args.query if args.query.isdigit() else fold(args.query) in fold(name)):
            continue
        if not (west <= lon <= east and south <= lat <= north):
            continue
        rows.append(dict(name=name, tsn=tsn, address=address.strip() or None, latitude=lat, longitude=lon,
                         facilities=labels(facilities), accessibility=labels(access),
                         modes=labels(modes, ","), short_platform=flag,
                         morning_peak=morning.strip() or None, afternoon_peak=afternoon.strip() or None))
    if warnings:
        meta.update(partial=True, skipped=skipped, warnings=warnings)
    if len(records) == skipped:
        raise ValueError("Unreadable facility file")
    meta.update(total=len(records), returned=len(rows), paging_complete=True)
    if not rows and skipped:
        raise ValueError("No verifiable matches in partial file. " + " ".join(warnings))
    if not rows:
        raise Invalid("No listing matches this name, TSN and area. Facilities unknown")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def catalogue():
    raw = checked_bytes(CATALOGUE, timeout=15, max_bytes=300_000, allowed_hosts={HOST},
                        expect_json=True, accept="application/json,*/*")
    return json.loads(raw)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", type=str.strip, help="name fragment or exact TSN")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if (args.query is not None and not fold(args.query)) or not (args.query or args.bbox):
            raise Invalid("Supply a location name, TSN or --bbox")
        package = catalogue()
        resource, = (r for r in package["result"]["resources"] if r["url"] == URL)
        if package["success"] is not True or resource["format"] != "CSV" or type(resource["size"]) is not int:
            raise ValueError("Changed resource metadata")
        modified = datetime.fromisoformat(resource["last_modified"]).date()
        age = (datetime.now(timezone.utc).date() - modified).days
        if age < 0:
            raise ValueError("Future resource date")
        meta.update(latest_data=str(modified), catalogue_url=CATALOGUE,
                    warning=("Possibly stale file over 90 days old. " if age > 90 else "") + NOTE)
        body = checked_bytes(URL, timeout=16, allowed_hosts={HOST}, max_bytes=2000000)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        if len(body) != resource["size"]:
            raise ValueError("Incomplete or changed CSV size")
        return select(body, args, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify NSW facilities: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL)
        print("File modified {latest_data} | retrieved {retrieved_at} | {returned} of {total} locations"
              "\n{warning}".format(**data["meta"]))
        if data["meta"].get("skipped"):
            print("Skipped locations", data["meta"]["skipped"])
        for warning in data["meta"].get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["name"], "| TSN", row["tsn"], "|", row["address"] or "Address unknown",
                  "| lat", row["latitude"], "lon", row["longitude"])
            print(", ".join(row["modes"] or ["unknown"]), "| Short platform flag", "unknown" if row["short_platform"] is None else row["short_platform"])
            print("Accessibility |", " | ".join(row["accessibility"] or ["unknown"]))
            print("Facilities |", " | ".join(row["facilities"] or ["unknown"]))
            print("Published peak periods | morning", row["morning_peak"] or "unknown",
                  "| afternoon", row["afternoon_peak"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
