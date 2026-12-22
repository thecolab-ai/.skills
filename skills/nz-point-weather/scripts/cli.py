#!/usr/bin/env python3
"""Hourly forecast and daily weather history for a point in New Zealand."""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope
from support import Parser, SkillError, cli_args, fetch, nzfetch, unusable
from weather import HISTORY_FIELDS, POWER_START, SOLAR_START, check_point, parse_forecast, parse_history

MET_HOST = "api.met.no"
MET_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
MET_PUBLISHER = "MET Norway (The Norwegian Meteorological Institute)"
MET_LICENCE = "NLOD 2.0 and CC BY 4.0; credit MET Norway"
POWER_HOST = "power.larc.nasa.gov"
POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
POWER_PUBLISHER = "NASA Langley Research Center, POWER Project"

FORECAST_NOTES = [
    "Model forecast for a grid cell, not a measurement. Wind is a mean at 10 m; no gusts or rain probability are supplied.",
    "Rain is for the 1 or 6 hours after each time; see precipitation_period_hours.",
    "Not a frost all-clear: air temperature above 0 C does not rule out ground frost or colder hollows.",
]
HISTORY_NOTES = [
    "Modelled values for a grid cell about 50 km across, not measurements at this point.",
    "Against nine NZ rain gauges (1 Sep to 20 Dec 2026) season rain totals ran from 24% low to 60% high. Prefer a nearby gauge.",
    "Not a frost record: at one Wairarapa station it showed 1 of 28 days at or below 0 C.",
    "Missing days are null and are left out of totals. They are not zero.",
    "Days follow local solar time, close to NZ standard time, not daylight time.",
]
GDD_METHOD = "Calculated here, not supplied by NASA: (daily max + min) / 2 - base, floored at 0 (McMaster and Wilhelm 1997, method 1)."
ET0_METHOD = "Calculated here, not supplied by NASA: FAO-56 Penman-Monteith reference evapotranspiration for short grass, from POWER inputs."


def local_today(zone: str) -> date:
    """Today at the point: the Chathams reach a new day 45 minutes before the mainland."""
    return datetime.now(ZoneInfo(zone)).date()


def day(text: str) -> date:
    try:
        if len(text) != 10:
            raise ValueError
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date like 2026-09-01") from exc


def truncate(value: float) -> float:
    """MET Norway rejects more than four decimals."""
    return math.trunc(value * 10000) / 10000


def forecast(args: argparse.Namespace) -> tuple[dict, dict]:
    zone = check_point(args.lat, args.lon)
    if not 1 <= args.hours <= 240:
        raise SkillError(2, "--hours must be between 1 and 240")
    lat, lon = truncate(args.lat), truncate(args.lon)
    url = f"{MET_URL}?{urlencode({'lat': lat, 'lon': lon})}"
    # MET Norway sets Expires about 30 minutes ahead and forbids repeats before then.
    body, stamp = fetch(url, MET_HOST, max_age=1800, timeout=10)
    try:
        record = parse_forecast(body, args.hours, zone, datetime.now(timezone.utc))
    except SkillError as exc:
        raise unusable(exc, url)
    meta = provenance(url, MET_PUBLISHER, licence=MET_LICENCE, latest_data=record["model_updated_at"], retrieved_at=stamp)
    return {"kind": "forecast", "lat": lat, "lon": lon, **record, "notes": FORECAST_NOTES}, meta


def history(args: argparse.Namespace) -> tuple[dict, dict]:
    zone = check_point(args.lat, args.lon)
    today = local_today(zone)
    end = args.end or today
    if args.start > end:
        raise SkillError(2, "--from must be on or before --to")
    if end > today:
        raise SkillError(2, f"--to is in the future; history ends at today, {today}")
    if args.start < POWER_START:
        raise SkillError(2, f"NASA POWER daily history starts on {POWER_START}")
    if args.gdd_base is not None and not (math.isfinite(args.gdd_base) and -10 <= args.gdd_base <= 40):
        raise SkillError(2, "--gdd-base must be a temperature in Celsius between -10 and 40")
    lat, lon = truncate(args.lat), truncate(args.lon)
    # POWER's solar day runs one calendar date behind NZ time east of the date line (Chathams).
    shift = 1 if lon < 0 else 0
    first, last = args.start - timedelta(days=shift), end - timedelta(days=shift)
    if last < POWER_START:
        raise SkillError(2, f"NASA POWER daily history starts on {POWER_START + timedelta(days=shift)} here")
    notes = list(HISTORY_NOTES)
    if first < POWER_START:
        notes.append(f"NASA POWER's record starts on {POWER_START + timedelta(days=shift)} here, so {args.start} is missing.")
    if first < SOLAR_START:
        notes.append(f"NASA POWER has no solar before {SOLAR_START + timedelta(days=shift)}, so solar"
                     + (" and evapotranspiration are" if args.et0 else " is") + " missing before then.")
    url = f"{POWER_URL}?" + urlencode({
        "parameters": ",".join(name for name, _ in HISTORY_FIELDS.values()),
        "community": "AG", "latitude": lat, "longitude": lon,
        "start": max(first, POWER_START).strftime("%Y%m%d"),
        "end": last.strftime("%Y%m%d"),
        "format": "JSON", "time-standard": "LST",
    }, safe=",")
    # One request per lookup, then six hours of cache. NASA says requests can take up to a minute.
    body, stamp = fetch(url, POWER_HOST, max_age=21600, timeout=60)
    try:
        record = parse_history(body, args.start, end, shift_days=shift, lat=lat, gdd_base=args.gdd_base, et0=args.et0)
    except SkillError as exc:
        raise unusable(exc, url)
    calculated = {}
    if args.gdd_base is not None:
        calculated["growing_degree_days_calculated"] = {"base_c": args.gdd_base, "method": GDD_METHOD}
    if args.et0:
        calculated["reference_evapotranspiration_mm_calculated"] = {"method": ET0_METHOD}
    if args.summary:
        del record["days"]
    latest = max(entry["latest_date"] for entry in record["summary"].values() if entry["latest_date"])
    meta = provenance(url, POWER_PUBLISHER, latest_data=latest, retrieved_at=stamp)
    return {
        "kind": "history", "lat": lat, "lon": lon, "from": args.start.isoformat(), "to": end.isoformat(),
        "time_zone": zone, **record, "calculated": calculated, "notes": notes,
    }, meta


def show(value: object) -> str:
    return "-" if value is None else str(value)


def print_forecast(record: dict) -> None:
    print(f"Forecast for {record['lat']}, {record['lon']} (grid height {record['grid_elevation_m']} m), "
          f"model updated {record['model_updated_at']}")
    print(f"Coverage: {record['coverage']['status']}, {record['coverage']['steps']} steps. Times are {record['time_zone']}.")
    print(f"{'Time':<23}{'Temp C':>7}{'RH %':>7}{'Wind m/s':>10}{'From deg':>10}{'Rain mm':>9}{'over h':>8}")
    for row in record["steps"]:
        print(f"{row['time_local']:<23}{show(row['air_temperature_c']):>7}{show(row['relative_humidity_pct']):>7}"
              f"{show(row['wind_speed_ms']):>10}{show(row['wind_from_direction_deg']):>10}"
              f"{show(row['precipitation_mm']):>9}{show(row['precipitation_period_hours']):>8}")


def print_history(record: dict) -> None:
    coverage = record["coverage"]
    print(f"Modelled history for {record['lat']}, {record['lon']}, {record['from']} to {record['to']}")
    print(f"Coverage: {coverage['status']}, {coverage['days_with_every_value']} of {coverage['days_in_range']} days have every value")
    for name, entry in record["summary"].items():
        parts = [f"{entry['days_with_data']}/{coverage['days_in_range']} days"]
        for key, label in (("total_of_days_with_data", "total"), ("mean_of_days_with_data", "mean")):
            if key in entry:
                parts.append(f"{label} {entry[key]}")
        for label in ("lowest", "highest"):
            if label in entry:
                parts.append(f"{label} {entry[label]['value']} on {entry[label]['date']}")
        if entry["missing_dates"]:
            parts.append(f"missing {', '.join(entry['missing_dates'][:4])}" + (" ..." if len(entry["missing_dates"]) > 4 else ""))
        print(f"  {name}: {'; '.join(parts)}")
    for item in record["calculated"].values():
        print(f"  {item['method']}" + (f" Base {item['base_c']} C." if "base_c" in item else ""))
    columns = [name for name in ("rain_mm", "temp_min_c", "temp_max_c", "relative_humidity_pct", "wind_10m_ms", "solar_mj_m2")]
    if record.get("days"):
        print(f"{'Date':<12}{'Rain mm':>9}{'Min C':>8}{'Max C':>8}{'RH %':>8}{'Wind m/s':>10}{'Solar MJ':>10}")
        for row in record["days"]:
            print(f"{row['date']:<12}" + "".join(f"{show(row[name]):>{width}}" for name, width in zip(columns, (9, 8, 8, 8, 10, 10))))


def build_parser() -> Parser:
    parser = Parser(description="Hourly forecast and daily modelled weather history for a point in New Zealand")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("forecast", help="MET Norway forecast: hourly for about 2.5 days, then 6-hourly")
    two = commands.add_parser("history", help="NASA POWER daily history on a grid of about 50 km")
    for command in (one, two):
        command.add_argument("--lat", type=float, required=True, help="latitude, negative in New Zealand")
        command.add_argument("--lon", type=float, required=True, help="longitude")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    one.add_argument("--hours", type=int, default=48, help="hours ahead, 1 to 240 (default 48)")
    two.add_argument("--from", dest="start", type=day, required=True, metavar="YYYY-MM-DD", help="first day, from 1981-01-01")
    two.add_argument("--to", dest="end", type=day, metavar="YYYY-MM-DD", help="last day (default today)")
    two.add_argument("--summary", action="store_true", help="leave out the daily rows")
    two.add_argument("--gdd-base", type=float, metavar="C", help="also calculate growing degree days above this base")
    two.add_argument("--et0", action="store_true", help="also calculate FAO-56 reference evapotranspiration")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    fallback = (POWER_URL, POWER_PUBLISHER) if "history" in argv else (MET_URL, MET_PUBLISHER)
    try:
        args = cli_args.parse(build_parser(), argv)
        record, meta = (forecast if args.command == "forecast" else history)(args)
    except SkillError as exc:
        if "--json" in argv:
            meta = provenance(exc.url or fallback[0], fallback[1])
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-point-weather: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(result_envelope([record], meta), indent=2, ensure_ascii=False))
        return 0
    (print_forecast if args.command == "forecast" else print_history)(record)
    for note in record["notes"]:
        print(f"Note: {note}")
    print(f"Source: {meta['publisher']}, {meta['source_url']}")
    print(f"Data to {meta['latest_data']}, retrieved {meta['retrieved_at']}" + (f". Licence: {meta['licence']}" if "licence" in meta else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
