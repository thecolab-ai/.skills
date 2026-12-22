#!/usr/bin/env python3
"""Observed daily and hourly weather records at New Zealand stations, from NOAA."""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from climate import DAILY_ELEMENTS, STATION_ID, distance_km, join_hourly, parse_daily, parse_stations, read_hourly
from provenance import error_envelope, provenance, result_envelope
from support import Parser, SkillError, cli_args, fetch, nzfetch, unusable

HOST = "www.ncei.noaa.gov"
PUBLISHER = "NOAA National Centers for Environmental Information"
SEARCH_URL = "https://www.ncei.noaa.gov/access/services/search/v1/data"
DAILY_URL = "https://www.ncei.noaa.gov/access/services/data/v1"
HOURLY_URL = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year"
HOURLY_LICENCE = "CC0-1.0"
DATASETS = {"daily": "daily-summaries", "hourly": "global-historical-climatology-network-hourly"}
# north,west,south,east; NOAA boxes cannot cross the date line, so Raoul and the Chathams need a second one.
BOXES = ("-28,165,-53,180", "-28,-180,-53,-175")
DAY = 86400

DAILY_NOTES = [
    "Days without data are unknown, not zero. Totals cover only the days counted.",
    "Values NOAA flagged as failed or uncertain are left out of totals and listed in reported_but_not_used. They can be real extremes.",
    "Recent rain and mean values follow the UTC day: about midday on the date shown to midday the next day, NZ time.",
    "NOAA derives most recent NZ values from reports shared internationally. They can differ from the official NZ climate record.",
]
HOURLY_NOTES = [
    "Hours without data are unknown, not zero.",
    "Do not add rain_reports together: their periods overlap. A null period_hours is NOAA's nominally hourly field, "
    "which some NZ stations fill only at 6-hourly report times.",
    "Dates asked for are local dates; every observation shows UTC and local time.",
]


def nz_today(zone: str = "Pacific/Auckland") -> date:
    return datetime.now(ZoneInfo(zone)).date()


def day(text: str) -> date:
    try:
        if len(text) != 10:
            raise ValueError
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date like 2026-07-01") from exc


def list_stations(dataset: str, year: int) -> tuple[list[dict], str, str]:
    """Return NZ stations, the first source URL and the oldest retrieval time."""
    stations: list[dict] = []
    urls, stamps = [], []
    for box in BOXES:
        query = {"dataset": DATASETS[dataset], "bbox": box, "limit": 1000}
        if dataset == "hourly":
            query |= {"startDate": f"{year}-01-01", "endDate": f"{year}-12-31"}
        url = f"{SEARCH_URL}?{urlencode(query, safe=',')}"
        body, stamp = fetch(url, HOST, max_age=DAY, timeout=30)
        try:
            stations += parse_stations(body, dataset)
        except SkillError as exc:
            raise unusable(exc, url)
        urls.append(url)
        stamps.append(stamp)
    if not stations:
        raise SkillError(5, f"NOAA listed no NZ {dataset} stations" + (f" for {year}" if dataset == "hourly" else ""), url=urls[0])
    return stations, urls[0], min(stamps)


def stations(args: argparse.Namespace) -> tuple[list[dict], dict]:
    if (args.lat is None) != (args.lon is None):
        raise SkillError(2, "give both --lat and --lon, or neither")
    if args.lat is not None and not (math.isfinite(args.lat) and -90 <= args.lat <= 90 and math.isfinite(args.lon) and -180 <= args.lon <= 180):
        raise SkillError(2, "--lat and --lon must be decimal degrees")
    if args.limit < 1:
        raise SkillError(2, "--limit must be 1 or more")
    year = args.year or nz_today().year
    if not 1900 <= year <= nz_today().year:
        raise SkillError(2, f"--year must be between 1900 and {nz_today().year}")
    found, urls, stamps = [], [], []
    for dataset in DATASETS if args.dataset == "both" else (args.dataset,):
        rows, url, stamp = list_stations(dataset, year)
        found += rows
        urls.append(url)
        stamps.append(stamp)
    if args.search:
        found = [row for row in found if args.search.casefold() in f"{row['station']} {row['name']}".casefold()]
        if not found:
            raise SkillError(2, f"no NZ {args.dataset} station name or ID contains {args.search!r}", url=urls[0])
    if args.lat is not None:
        for row in found:
            row["distance_km"] = round(distance_km(args.lat, args.lon, row["lat"], row["lon"]), 1)
        found.sort(key=lambda row: row["distance_km"])
    else:
        found.sort(key=lambda row: (row["dataset"], row["name"]))
    meta = provenance(urls[0], PUBLISHER, latest_data=max(row["to"] for row in found), retrieved_at=min(stamps))
    shown = found[:args.limit]
    return [{"kind": "stations", "hourly_year": year, "matching": len(found), "returned": len(shown), "stations": shown,
             "notes": ["The from and to dates are the first and last value. Records between them can have long gaps; "
                       "use daily or hourly to see the day count."]}], meta


def check_range(args: argparse.Namespace) -> None:
    if not STATION_ID.fullmatch(args.station):
        raise SkillError(2, f"{args.station!r} is not a NOAA station ID for New Zealand, such as NZM00093110; run the stations command")
    if args.start > args.end:
        raise SkillError(2, "--from must be on or before --to")
    today = nz_today("Pacific/Chatham")  # the first part of the country to reach a new day
    if args.end > today:
        raise SkillError(2, f"--to is in the future; today is {today}")
    if args.start.year < 1900:
        raise SkillError(2, "--from must be 1900 or later")


def daily(args: argparse.Namespace) -> tuple[list[dict], dict]:
    check_range(args)
    known, search_url, _ = list_stations("daily", args.end.year)
    station = next((row for row in known if row["station"] == args.station), None)
    if station is None:
        raise SkillError(2, f"{args.station} has no NOAA daily record. Only {len(known)} NZ stations do; "
                            "run stations --dataset daily, or try the hourly command", url=search_url)
    url = f"{DAILY_URL}?" + urlencode({
        "dataset": DATASETS["daily"], "stations": args.station, "startDate": args.start, "endDate": args.end,
        "dataTypes": ",".join(DAILY_ELEMENTS.values()), "units": "metric", "format": "csv", "includeAttributes": "true",
    }, safe=",")
    body, stamp = fetch(url, HOST, max_age=DAY, timeout=30)
    try:
        record = parse_daily(body, args.station, args.start, args.end)
    except SkillError as exc:
        raise unusable(exc, url)
    if args.summary:
        del record["days"]
    latest = max((entry["latest_date"] for entry in record["summary"].values() if entry["latest_date"]), default=None)
    meta = provenance(url, PUBLISHER, latest_data=latest, retrieved_at=stamp)
    return [{"kind": "daily", "station": args.station, "name": station["name"], "lat": station["lat"], "lon": station["lon"],
             "from": args.start.isoformat(), "to": args.end.isoformat(), "station_record": station["elements"],
             **record, "notes": DAILY_NOTES}], meta


def hourly(args: argparse.Namespace) -> tuple[list[dict], dict]:
    check_range(args)
    if (args.end - args.start).days + 1 > 366:
        raise SkillError(2, "hourly covers up to 366 days at a time; the source files are large")
    # NZ is ahead of UTC, so the first local day starts on the previous UTC date. The last day's rain can be in a
    # report timed up to 24 hours after it ends, which is on the next UTC date.
    years = range((args.start - timedelta(days=1)).year, (args.end + timedelta(days=1)).year + 1)
    files, urls, stamps, absent, waits = [], [], [], [], []
    for year in years:
        url = f"{HOURLY_URL}/{year}/psv/GHCNh_{args.station}_{year}.psv"
        try:
            body, stamp = fetch(url, HOST, max_age=DAY, timeout=60)
        except SkillError as exc:
            if "HTTP 404" not in str(exc) or getattr(exc.__cause__, "limited", False):
                raise
            absent.append(year)
            continue
        try:  # before the next request, so a bad file is named, not kept, and has its own wait
            files.append(read_hourly(body, args.station, args.start, args.end))
        except SkillError as exc:
            raise unusable(exc, url)
        waits.append(nzfetch.earlier_wait())
        urls.append(url)
        stamps.append(stamp)
    if not files:
        raise SkillError(5, f"NOAA has no hourly file for {args.station} in {', '.join(map(str, absent))}. "
                            "Check the ID with: stations --dataset hourly --year YEAR", url=url)
    try:
        record = join_hourly(files, args.station, args.start, args.end)
    except SkillError as exc:
        # About all the files together, so name the one that asked for a wait, if any did.
        exc.url, exc.retry_after = next(((url, wait) for url, wait in zip(urls, waits) if wait), (urls[0], None))
        raise unusable(exc, *urls)
    if args.summary:
        del record["hours"]
    # A rain report timed after the range is newer than its last observation.
    after = record["summary"]["rain_reports"]["reports_after_the_range"]
    latest = after[-1]["time_local"] if after else record["coverage"]["last_observation_local"]
    meta = provenance(urls[0], PUBLISHER, licence=HOURLY_LICENCE, latest_data=latest, retrieved_at=min(stamps))
    return [{"kind": "hourly", "station": args.station, "from": args.start.isoformat(), "to": args.end.isoformat(),
             "source_files": urls, "years_without_a_file": absent, **record, "notes": HOURLY_NOTES}], meta


def show(value: object) -> str:
    return "-" if value is None else str(value)


def print_stations(record: dict) -> None:
    print(f"{record['returned']} of {record['matching']} matching records (hourly records are for {record['hourly_year']})")
    for row in record["stations"]:
        away = f"{row['distance_km']} km  " if "distance_km" in row else ""
        rain = row["elements"].get("rain_mm")
        extra = f"; rain {rain['from']} to {rain['to']}" if rain else "; no daily rain" if row["dataset"] == "daily" else ""
        print(f"{row['dataset']:<7}{row['station']}  {away}{row['name']} ({row['lat']}, {row['lon']}): {row['from']} to {row['to']}{extra}")


def print_daily(record: dict) -> None:
    total = record["coverage"]["days_in_range"]
    print(f"{record['name']} ({record['station']}), {record['from']} to {record['to']}: {record['coverage']['status']}")
    for name, entry in record["summary"].items():
        parts = [f"{entry['days_with_data']} of {total} days have data"]
        if entry.get("part_day_dates"):
            parts[0] += f", {len(entry['part_day_dates'])} of them for part of the day only"
        if "total_mm_of_days_with_data" in entry:
            parts.append(f"total {entry['total_mm_of_days_with_data']} on those days")
        if "mean_of_days_with_data" in entry:
            parts.append(f"mean {entry['mean_of_days_with_data']}")
        for label in ("lowest", "highest"):
            if label in entry:
                parts.append(f"{label} {entry[label]['value']} on {entry[label]['date']}"
                             + (" (part of the day only)" if "part_of_day_only" in entry[label] else ""))
        print(f"  {name}: {'; '.join(parts)}")
        if entry.get("warning"):
            print(f"    {entry['warning']}: {', '.join(entry['part_day_dates'][:5])}"
                  + (f" and {len(entry['part_day_dates']) - 5} more" if len(entry["part_day_dates"]) > 5 else ""))
        for item in entry["reported_but_not_used"][:5]:
            print(f"    not used: {item['reported_value']} on {item['date']} ({item['reason']})")
        if len(entry["reported_but_not_used"]) > 5:
            print(f"    and {len(entry['reported_but_not_used']) - 5} more; see --json")
    if record.get("days"):
        print(f"{'Date':<12}{'Rain mm':>9}{'Max C':>8}{'Min C':>8}{'Mean C':>8}")
        part_days = record["summary"]["rain_mm"].get("part_day_dates", [])
        for row in record["days"]:
            rain = show(row["rain_mm"]) + ("*" if row["date"] in part_days else "")
            print(f"{row['date']:<12}{rain:>9}{show(row['temp_max_c']):>8}{show(row['temp_min_c']):>8}{show(row['temp_mean_c']):>8}")
        if part_days:
            print("* rain for part of the day only")


def print_hourly(record: dict) -> None:
    coverage = record["coverage"]
    print(f"{record['name']} ({record['station']}), {record['from']} to {record['to']}, {record['time_zone']}: {coverage['status']}")
    print(f"  {coverage['hours_with_an_observation']} of {coverage['hours_in_range']} hours have an observation"
          + (f", {coverage['first_observation_local']} to {coverage['last_observation_local']}" if coverage["first_observation_local"]
             else ". That means unknown, not calm. Only a later rain report reaches back into the range"))
    if coverage["fields_with_hours_missing"]:
        print(f"  Hours missing for: {', '.join(coverage['fields_with_hours_missing'])}. A lowest or highest there covers only the hours with data")
    if coverage["days_without_any_observation"]:
        print(f"  Days without any: {', '.join(coverage['days_without_any_observation'][:8])}")
    if record["years_without_a_file"]:
        print(f"  NOAA has no file for: {', '.join(map(str, record['years_without_a_file']))}")
    for name, entry in record["summary"].items():
        if name == "rain_reports":
            print(f"  rain: {entry['reports']} reports timed in the range, {entry['reports_without_a_stated_period']} without a stated period"
                  + (f", {entry['values_not_used']} suspect values not used" if entry["values_not_used"] else "")
                  + f"; {entry['hours_covered']} hours covered, {entry['hours_not_covered']} not")
            for report in entry["reports_after_the_range"]:
                print(f"    also {report['mm']} mm in the {report['period_hours']} hours to {report['time_local']}, partly or wholly for this range")
            if entry.get("warning"):
                print(f"    {entry['warning']}")
            continue
        parts = [f"{entry['hours_with_data']} of {coverage['hours_in_range']} hours"]
        parts += [f"{label} {entry[label]['value']} at {entry[label]['time_local']}" for label in ("lowest", "highest") if label in entry]
        if entry["values_not_used"]:
            parts.append(f"{entry['values_not_used']} suspect values not used")
        print(f"  {name}: {'; '.join(parts)}")
    if record.get("hours"):
        print(f"{'Local time':<24}{'Temp C':>7}{'RH %':>7}{'Wind m/s':>10}{'From':>7}  Rain reports")
        for row in record["hours"]:
            rain = ", ".join(f"{item['mm']} mm/{item['period_hours'] or '?'} h" for item in row["rain_reports"]) or "-"
            print(f"{row['time_local']:<24}{show(row['temperature_c']):>7}{show(row['relative_humidity_pct']):>7}"
                  f"{show(row['wind_speed_ms']):>10}{show(row['wind_from_direction_deg']):>7}  {rain}")


def build_parser() -> Parser:
    parser = Parser(description="Observed daily and hourly weather records at New Zealand stations, from NOAA")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("stations", help="find NZ stations and the dates each record spans")
    one.add_argument("--search", help="text in the station name or ID")
    one.add_argument("--lat", type=float, help="sort by distance from this latitude")
    one.add_argument("--lon", type=float, help="sort by distance from this longitude")
    one.add_argument("--dataset", choices=("daily", "hourly", "both"), default="both")
    one.add_argument("--year", type=int, help="year for the hourly list (default this year)")
    one.add_argument("--limit", type=int, default=100, help="records to return (default 100)")
    two = commands.add_parser("daily", help="daily rain and maximum, minimum and mean temperature")
    three = commands.add_parser("hourly", help="hourly temperature, humidity, wind and rain reports")
    for command in (two, three):
        command.add_argument("--station", required=True, help="NOAA station ID, such as NZM00093110")
        command.add_argument("--from", dest="start", type=day, required=True, metavar="YYYY-MM-DD", help="first day")
        command.add_argument("--to", dest="end", type=day, required=True, metavar="YYYY-MM-DD", help="last day")
        command.add_argument("--summary", action="store_true", help="leave out the daily or hourly rows")
    for command in (one, two, three):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(build_parser(), argv)
        results, meta = {"stations": stations, "daily": daily, "hourly": hourly}[args.command](args)
    except SkillError as exc:
        if "--json" in argv:
            meta = provenance(exc.url or DAILY_URL, PUBLISHER)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-climate-history: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        return 0
    {"stations": print_stations, "daily": print_daily, "hourly": print_hourly}[args.command](results[0])
    for note in results[0]["notes"]:
        print(f"Note: {note}")
    print(f"Source: {meta['publisher']}, {', '.join(results[0].get('source_files') or [meta['source_url']])}")
    print(f"Data to {meta.get('latest_data', 'unknown')}, retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
