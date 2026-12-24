#!/usr/bin/env python3
"""Read historical Victorian train station entry estimates for one financial year."""
import unicodedata
import html
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Department of Transport and Planning, Victoria"
HOST = "opendata.transport.vic.gov.au"
BASE = "https://opendata.transport.vic.gov.au"
ZONE = "Australia/Melbourne"
COLUMNS = "Fin_year Stop_ID Stop_name Stop_lat Stop_long Pax_annual".split()
AVERAGES = ("Pax_weekday Pax_norm_weekday Pax_sch_hol_weekday Pax_Saturday Pax_Sunday "
            "Pax_pre_AM_peak Pax_AM_peak Pax_interpeak Pax_PM_peak Pax_PM_late").split()
COVERAGE = {
    "metro": "Southern Cross excludes gates to platforms 1–8. Other metropolitan stations include entries "
             "for regional trains. Within-station transfers excluded.",
    "regional": "Southern Cross includes only gates to platforms 1–8. Other metropolitan stations excluded. "
                "Outside myki, estimates rely on manual conductor counts.",
}
NOTE = ("Historical estimates only. Rounded to nearest 50, with estimates below 50 rounded up to 50. "
        "Station entries differ from network patronage. ")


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


def resource(args, meta):
    mode = "metropolitan" if args.network == "metro" else "regional"
    package = f"annual-{mode}-train-station-patronage-station-entries"
    url = f"{BASE}/api/3/action/package_show?id={package}"
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True)
    if data["success"] is not True or data.get("error") or data["result"]["name"] != package:
        raise ValueError("Unexpected station entries catalogue")
    today = datetime.now(ZoneInfo(ZONE)).date()
    releases = data["result"]["resources"]
    if not isinstance(releases, list) or data["result"].get("num_resources", len(releases)) != len(releases):
        raise ValueError("Incomplete list of annual releases")
    choices = {}
    for item in releases:
        start = datetime.fromisoformat(item["reporting_period_start"]).date()
        end = datetime.fromisoformat(item["reporting_period_end"]).date()
        year = f"{start.year}-{end.year}"
        expected = f"Annual {mode} train station patronage (station entries) - {year}"
        if (item["format"] != "CSV" or item["name"] != expected or year in choices
                or (start.month, start.day, end.month, end.day) != (7, 1, 6, 30)
                or end.year != start.year + 1 or end >= today):
            raise ValueError("Unexpected, duplicate or incomplete reporting period")
        choices[year] = item
    if not choices:
        if data["result"].get("num_resources") != 0:
            raise ValueError("No annual releases")
        meta.update(source_url=BASE + "/dataset/" + package, network=args.network, financial_year=args.year,
                    total=0, returned=0, paging_complete=True,
                    warning="No annual releases are listed. Station entries unknown.")
        return None
    year = args.year or max(choices)
    if year not in choices:
        raise InputError(f"Unknown financial year. Available: {', '.join(sorted(choices))}")
    item = choices[year]
    link = item["url"]
    if not link.startswith(BASE + "/dataset/") or type(item["size"]) is not int or not 0 < item["size"] <= 250000:
        raise ValueError("Unexpected CSV URL or length")
    meta.update(source_url=link, catalogue=BASE + "/dataset/" + package, network=args.network,
                financial_year=year, latest_available=max(choices), latest_data=item["reporting_period_end"][:10],
                timezone=ZONE, units="estimated station entries", warning=NOTE + COVERAGE[args.network])
    definitions = item.get("attributes", [])
    meta["definitions"] = {d["db_name"]: d["definition"] for d in definitions if d["db_name"] in AVERAGES}
    raw, _, _ = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=15, max_bytes=250000, same_page=True)
    if len(raw) != item["size"]:
        raise ValueError("Incomplete or changed station entries CSV")
    return raw


def select(raw, args, meta):
    table = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    fields = COLUMNS + (AVERAGES if args.network == "metro" else [])
    if next(table, []) != fields:
        raise ValueError("Changed station entry columns")
    year = meta["financial_year"]
    label = f"FY{year[2:4]}-{year[-2:]}"
    seen = set()
    rows = []
    query = plain(args.station) if args.station else ""
    west, south, east, north = args.bbox or (-180, -90, 180, 90)
    for record in table:
        if len(record) != len(fields):
            raise ValueError("Incomplete record")
        fy, key, name, lat, lon, *numbers = record
        x, y = float(lon), float(lat)
        if fy != label or not key.isdecimal() or key in seen or not name.strip() or not (140 < x < 151 and -40 < y < -33):
            raise ValueError("Unexpected year, station ID, name or location")
        seen.add(key)
        if any(not n.isdecimal() or int(n) % 50 for n in numbers):
            raise ValueError("Missing or unexpected station entry estimate")
        if not (args.station == key or query in plain(name)) or not (west <= x <= east and south <= y <= north):
            continue
        rows.append(dict(stop_id=key, station=name, longitude=x, latitude=y, annual_entries=int(numbers[0]),
                         daily_averages=dict(zip(AVERAGES, map(int, numbers[1:]))) or None))
    if not seen:
        meta["warning"] += " This release lists no stations. Station entries unknown."
    elif not rows:
        raise InputError("No matching station in this network, area and year")
    meta.update(total=len(seen), returned=len(rows), paging_complete=True)
    return envelope(rows, args, meta)


def envelope(rows, args, meta):
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("network", choices=COVERAGE)
    parser.add_argument("station", nargs="?", type=str.strip, help="station name fragment or exact Stop_ID")
    parser.add_argument("--year", help="financial year YYYY-YYYY, defaults to latest published")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    meta = provenance("https://opendata.transport.vic.gov.au/dataset/annual-metropolitan-train-station-patronage-station-entries", OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if (args.station is not None and not plain(args.station)) or args.year == "":
            raise InputError("Use a nonblank station or year")
        raw = resource(args, meta)
        meta["retrieved_at"] = provenance(meta["source_url"], OWNER)["retrieved_at"]
        return envelope([], args, meta) if raw is None else select(raw, args, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (csv.Error, ValueError, TypeError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify station estimates: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {meta['source_url']}")
        print(f"{meta['network']} FY {meta['financial_year'] or 'unknown'} | {meta['returned']} of {meta['total']} stations")
        print(meta["warning"])
        for row in data["results"]:
            print("{stop_id} {station} | {annual_entries:,} annual entries".format(**row))
            for key, value in (row["daily_averages"] or {}).items():
                print(" ", meta["definitions"].get(key, key + " average"), f"{value:,}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
