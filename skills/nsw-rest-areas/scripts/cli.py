#!/usr/bin/env python3
"""Read the Transport for NSW rest area directory, including closed and undated-status sites."""
import argparse
import csv
import html
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "opendata.transport.nsw.gov.au"
CATALOGUE = f"https://{HOST}/data/api/3/action/package_show?id=nsw-rest-areas"
RID = "6f2bcede-9d55-4315-b609-dffa30510894"
OWNER = "Transport for NSW"
FACILITIES = ("disabled_toilet", "picnic_table", "shelter", "playground", "bbq", "fuel_available",
              "food_available", "litter_bins", "driver_reviver")
FIELDS = ("rest_area_number", "rest_area_name", "road_name", "suburb", "vehicle_type", "category",
          "site_status", "access_direction", "access_direction_cardinal", "side_of_road", "distance_from")
OPTIONAL = ("lga", "region", "responsible_authority")
VEHICLES = {"Light Vehicle Only": {"light"}, "HEAVY VEHICLES ONLY": {"heavy"},
            "BOTH LIGHT AND HEAVY VEHICLES": {"light", "heavy"}}
NOTE = ("Directory only. Includes closed sites. Status and facilities are historical listings. "
        "Current access, temporary closures, vacancies and missing values are unknown. Inspection bays excluded.")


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


def parse(body, today):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    required = set(FIELDS + FACILITIES + ("last_updated", "latitude", "longitude", "toilets"))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not required <= set(reader.fieldnames):
        raise ValueError("changed directory columns")
    records = list(reader)
    numbers = Counter((r["rest_area_number"] or "").strip() for r in records)
    areas, skipped = [], []
    for pos, raw in enumerate(records, 1):
        number = (raw["rest_area_number"] or "").strip()
        try:
            if number and numbers[number] > 1:
                raise ValueError("repeated area number")
            areas.append(area(raw, today))
        except (ValueError, KeyError) as exc:
            skipped.append(dict(position=pos, rest_area_number=number or None,
                                rest_area_name=raw["rest_area_name"], reason=str(exc)))
    if not areas:
        raise ValueError("No verifiable rest area records")
    return areas, skipped, [key for key in OPTIONAL if key not in reader.fieldnames]


def area(raw, today):
    if None in raw or None in raw.values():
        raise ValueError("truncated or malformed row")
    row = {key: raw.get(key, "").strip() or None for key in FIELDS + OPTIONAL}
    if any("\ufffd" in value for value in row.values() if value):
        raise ValueError("damaged directory text")
    number = row["rest_area_number"]
    if (not number or not number.isdigit() or not row["rest_area_name"]
            or not row["road_name"] or not row["suburb"] or row["vehicle_type"] not in VEHICLES):
        raise ValueError("missing or changed area details")
    if not re.fullmatch(r"[0-9]{8}", raw["last_updated"]):
        raise ValueError("invalid record date")
    stamp = datetime.strptime(raw["last_updated"], "%Y%m%d").date()
    if stamp > today:
        raise ValueError("future directory record")
    row["last_updated"] = stamp.isoformat()
    lat, lon = float(raw["latitude"]), float(raw["longitude"])
    if not (-38 < lat < -27 and 140 < lon < 154):
        raise ValueError("point outside NSW bounds")
    row.update(latitude=lat, longitude=lon)
    toilets = raw["toilets"].strip()
    if toilets and not re.fullmatch("[0-9]+", toilets):
        raise ValueError("invalid toilet count")
    row["toilets"] = int(toilets) if toilets else None
    row["facilities"] = {key: {"TRUE": True, "FALSE": False, "": None}[raw[key].strip()] for key in FACILITIES}
    return row


def road_text(value):
    return re.sub(r"\bhwy\b", "highway", plain(value))


def matches(row, args):
    if args.road:
        road = row["road_name"]
        if plain(args.road) not in plain(road) and road_text(args.road) not in road_text(road):
            return False
    for key, value in (("rest_area_name", args.name), ("suburb", args.suburb), ("lga", args.lga)):
        if value and plain(value) not in plain(row[key]):
            return False
    if args.vehicle and args.vehicle not in VEHICLES[row["vehicle_type"]]:
        return False
    for facility in args.facility:
        if facility == "toilets":
            if not row["toilets"]:
                return False
        elif row["facilities"][facility] is not True:
            return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["longitude"] <= e and s <= row["latitude"] <= n
    return True


def lookup(args):
    if not 1 <= args.limit <= 1000 or any(v is not None and not plain(v) for v in (
            args.road, args.name, args.suburb, args.lga)):
        raise Invalid("use a limit of 1–1000 and nonblank filters")
    options = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    raw, _, final = nzfetch.fetch_bytes(CATALOGUE, accept="application/json,*/*", expect_json=True, **options)
    target = urlsplit(final)
    if (target._replace(query="", fragment="").geturl().rstrip("/") != CATALOGUE.split("?")[0]
            or parse_qsl(target.query, keep_blank_values=True) != [("id", "nsw-rest-areas")]):
        raise ValueError("Unexpected catalogue redirect")
    info = json.loads(raw.decode("utf-8-sig"))
    if info["success"] is not True or info["result"]["name"] != "nsw-rest-areas":
        raise ValueError("unexpected catalogue result")
    item, = [r for r in info["result"]["resources"] if r["id"] == RID]
    url = item["url"]
    if (item["name"] != "NSW Rest Areas - CSV Format" or item["format"] != "CSV"
            or not url.startswith(f"https://{HOST}/data/dataset/") or not url.endswith(".csv")):
        raise ValueError("changed rest area resource")
    # CKAN links may identify a different export even if the metadata matches.
    path = urlsplit(url).path
    if "/resource/" in path and path.split("/resource/", 1)[1].split("/", 1)[0] != RID:
        raise ValueError("CSV link points to a different resource")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    release = datetime.fromisoformat(item["last_modified"]).date()
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url:
        raise ValueError("Unexpected rest area download redirect")
    if len(body) != item["size"]:
        raise ValueError("CSV size differs from catalogue")
    rows, skipped, missing = parse(body, today)
    if args.lga and "lga" in missing:
        raise ValueError("Directory lacks the lga column needed for this filter")
    latest = max((r["last_updated"] for r in rows), default=None)
    stale = latest is not None and (today - datetime.fromisoformat(latest).date()).days > 93
    if release > today:
        raise ValueError(f"invalid directory date {latest}, file {release}")
    stale = stale or (today - release).days > 93
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: r["rest_area_name"])
    results = found[:args.limit]
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=latest)
    meta.update(file_modified=release.isoformat(), listed=len(rows), matched=len(found), returned=len(results),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                paging_complete=True, truncated=len(found) > len(results), warning=("Directory over 93 days old. " if stale else "") + NOTE)
    if missing:
        meta["warning"] += " Missing directory columns: " + ", ".join(missing)
    if not found:
        if skipped:
            return error_envelope(6, "An unreadable rest area might match", meta)
        raise Invalid("no matching directory entries, unlisted facilities are unknown")
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in results], meta)
    return result_envelope(results, meta)


def show_skipped(meta, stream):
    print("Partial. Skipped", meta["skipped_count"], file=stream)
    for row in meta["skipped"]:
        print("Row", row["position"], "|", row["rest_area_number"] or "unknown number",
              row["rest_area_name"] or "unnamed", "|", row["reason"], file=stream)


def display(data):
    meta = data["meta"]
    print(meta["warning"])
    if meta["partial"]:
        show_skipped(meta, sys.stdout)
    print(f"{OWNER} | {meta['returned']} of {meta['matched']} matches | latest record {meta.get('latest_data', 'unknown')}")
    print(meta["source_url"], "| file modified", meta["file_modified"], "| retrieved", meta["retrieved_at"], "| CC BY 4.0")
    for row in data["results"]:
        print(row["rest_area_number"], row["rest_area_name"], "|", row["site_status"] or "status unknown",
              "as listed", row["last_updated"], "|", row["vehicle_type"])
        print(row["road_name"], row["suburb"], row["distance_from"] or "", row["latitude"], row["longitude"])
        print("LGA", row["lga"] or "unknown", "| region", row["region"] or "unknown",
              "| responsible authority", row["responsible_authority"] or "unknown")
        print("Direction", row["access_direction_cardinal"] or "unknown", "|", row["access_direction"] or "unknown",
              "| side", row["side_of_road"] or "unknown", "|", row["category"] or "unknown category")
        print("Toilets", row["toilets"] if row["toilets"] is not None else "unknown",
              "| listed true", ", ".join(k for k, v in row["facilities"].items() if v) or "none listed")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    for key in ("road", "name", "suburb", "lga"):
        parser.add_argument("--" + key, help="substring")
    parser.add_argument("--vehicle", choices=["light", "heavy"])
    parser.add_argument("--facility", action="append", choices=FACILITIES + ("toilets",), default=[])
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if machine:
            print(json.dumps(data, ensure_ascii=False))
        elif "error" in data:
            print(data["error"]["message"], file=sys.stderr)
            show_skipped(data["meta"], sys.stderr)
        else:
            display(data)
        return data.get("error", {}).get("code", 0)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, csv.Error, AttributeError) as exc:
        code, message = 6, f"cannot verify rest areas: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(CATALOGUE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
