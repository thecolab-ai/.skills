#!/usr/bin/env python3
"""Search the Queensland Rail station facilities directory published by Brisbane City Council."""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

DATASET = "railway-station-facilities"
SOURCE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/" + DATASET
EXPORT = SOURCE + "/exports/json"
PUBLISHER = "Brisbane City Council"
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Weekly directory. Read notices before facilities. No live service, lift status or vacancies. "
          "Hours are customer service hours in AEST (UTC+10). Additional hours can refer to past dates. "
          "Missing information is unknown.")
FIELDS = {
    "station": "title", "street": "al", "suburb": "sub", "postcode": "pcode", "notice": "stdet",
    "customer_service_hours": "ohours", "additional_hours": "adhours", "hours_note": "ahrnote",
    "car_bays": "cbay", "zone_access": "zn", "platform_details": "hpdet", "step_gap": "sginfor",
    "map_pdf": "pdffile", "audio_map": "audiofile",
}
OPTIONAL = {"notice", "additional_hours", "hours_note", "car_bays", "platform_details", "map_pdf", "audio_map"}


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
        raise ValueError("unexpected station dataset")
    default, custom = data["metas"]["default"], data["metas"]["custom"]
    count = default["records_count"]
    if type(count) is not int or count < 1 or default["license"] != "CC BY 4.0":
        raise ValueError("missing record count or changed licence")
    updated = date.fromisoformat(custom["last-updated-custom"])
    due = date.fromisoformat(custom["update-due-custom"])
    if updated > today + timedelta(days=1):
        raise ValueError(f"future weekly snapshot (updated {updated})")
    return count, updated, due


def station_record(row):
    if not isinstance(row, dict):
        raise ValueError("invalid station")
    item = {}
    for key, column in FIELDS.items():
        value = row.get(column) if key in OPTIONAL else row[column]
        if key in OPTIONAL and (value is None or isinstance(value, str) and not value.strip()):
            item[key] = None
        elif isinstance(value, str) and value.strip():
            item[key] = value.strip()
        else:
            raise ValueError(f"missing or invalid {column}")
    for key in ("map_pdf", "audio_map"):
        if item[key] and urlsplit(item[key])[:2] != ("https", "www.queenslandrail.com.au"):
            raise ValueError("unexpected map link")
    for key, col in (("lines", "ln"), ("facilities", "facility")):
        values = row.get(col) if key == "facilities" else row[col]
        if key == "facilities" and values == []:
            values = None
        if not (key == "facilities" and values is None):
            if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
                raise ValueError(f"invalid {col}")
        item[key] = values
    if not (len(item["postcode"]) == 4 and item["postcode"].isdecimal()):
        raise ValueError("invalid postcode")
    if item["car_bays"] is not None and not item["car_bays"].isdecimal():
        raise ValueError("unexpected car bay count")
    lon, lat = row["location"]["lon"], row["location"]["lat"]
    if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int))
            and 151 < lon < 154 and -29 < lat < -25):
        raise ValueError("invalid station coordinates")
    item.update(longitude=lon, latitude=lat)
    return item


def parse_stations(rows, count):
    if not isinstance(rows, list) or not rows or len(rows) != count:
        raise ValueError(f"incomplete export, expected {count} stations")
    stations = {}
    skipped = []
    for index, row in enumerate(rows, 1):
        try:
            item = station_record(row)
        except (ValueError, KeyError, TypeError):
            skipped.append(index)
            continue
        name = item["station"].casefold()
        if name in stations:
            raise ValueError("duplicate station")
        stations[name] = item
    if not stations:
        raise ValueError("no readable station records")
    return list(stations.values()), skipped


def search(args):
    filters = (args.station, args.postcode, args.line, args.facility)
    if not (any(filters) or args.bbox) or any(x is not None and not plain(x) for x in filters):
        raise InputError("provide a non-empty --station, --postcode, --line, --facility or --bbox")
    if not 1 <= args.limit <= 500:
        raise InputError("--limit must be 1 to 500")
    options = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=3_000_000)
    info = nzfetch.fetch_json(SOURCE, **options)
    today = datetime.now(AEST).date()
    count, updated, due = metadata(info, today)
    stations, skipped = parse_stations(nzfetch.fetch_json(EXPORT, **options), count)
    warning = ""
    if skipped:
        warning = f" Partial export. Skipped {len(skipped)} station rows: " + ", ".join(map(str, skipped))
    matches = []
    for station in stations:
        if args.station and plain(args.station) not in plain(station["station"]):
            continue
        if args.postcode and args.postcode.strip() != station["postcode"]:
            continue
        if args.line and plain(args.line) not in [plain(v) for v in station["lines"]]:
            continue
        if args.facility and plain(args.facility) not in [plain(v) for v in station["facilities"] or []]:
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= station["longitude"] <= east and south <= station["latitude"] <= north):
                continue
        matches.append(station)
    if not matches:
        raise InputError("no stations listed for these filters in the directory" + warning)
    matches.sort(key=lambda s: s["station"])
    kept = matches[:args.limit]
    meta = provenance(EXPORT, PUBLISHER, licence="CC BY 4.0", latest_data=updated.isoformat())
    if today > due or (today - updated).days > 7:
        meta["warning"] = f"Weekly snapshot may be out of date. Council update due {due}."
    if warning:
        meta["warning"] = (meta.get("warning", "") + warning).strip()
    meta.update(skipped_rows=skipped, skipped_count=len(skipped), partial=bool(skipped),
                update_due=due.isoformat(), source_records=count,
                matched=len(matches), returned=len(kept), complete=not skipped and len(matches) == len(kept), caveat=CAVEAT)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["longitude"], s["latitude"]]}}
                                 for s in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['returned']} of {meta['matched']} matching stations | updated {meta['latest_data']}")
    print(f"{EXPORT} (retrieved {meta['retrieved_at']})")
    print(CAVEAT)
    if "warning" in meta:
        print(meta["warning"])
    for station in payload["results"]:
        print(f"\n{station['station']} | {station['street']}, {station['suburb']} {station['postcode']}")
        for key in ("notice", "customer_service_hours", "additional_hours", "hours_note", "zone_access",
                    "platform_details", "step_gap", "lines", "facilities", "car_bays", "map_pdf", "audio_map"):
            value = station[key]
            if isinstance(value, list):
                value = ", ".join(value)
            print(key.replace("_", " ").capitalize() + ":", value or "unknown")
        print(f"Latitude {station['latitude']}  Longitude {station['longitude']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("search")
    cmd.add_argument("--station", help="part of station name")
    cmd.add_argument("--postcode", help="exact station postcode")
    cmd.add_argument("--line", help="exact line name")
    cmd.add_argument("--facility", help="exact listed facility")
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
        code, message = 6, f"station data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
