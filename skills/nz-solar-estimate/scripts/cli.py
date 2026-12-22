#!/usr/bin/env python3
"""Solar panel output for a New Zealand location, as reported by the PVGIS model."""
from __future__ import annotations

import argparse
import json
import math
import re
import urllib.parse
from typing import Any

from support import ArgumentParser, SkillError, decode, fetch, number, run

API = "https://re.jrc.ec.europa.eu/api/v5_3/PVcalc"
HOSTS = ("re.jrc.ec.europa.eu",)
OUT_OF_SERVICE = "https://joint-research-centre.ec.europa.eu/temporary-unavailability-services_en"  # where PVGIS redirects when it is off
PUBLISHER = "European Commission, Joint Research Centre (PVGIS)"
LICENCE = (
    "Free with no restriction on use; acknowledge PVGIS © European Union, Joint Research Centre: "
    "https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/general-information/"
    "usage-conditions-data-protection_en"
)
FACINGS = {"north": 0, "north-east": 45, "east": 90, "south-east": 135, "south": 180, "south-west": 225, "west": 270, "north-west": 315}
COMPARED = ("north", "north-east", "north-west", "east", "west")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
NOTE = (
    "A long-run average from the PVGIS model, not a forecast or a quote. Hills are included; trees, buildings, dirt, "
    "panel ageing and any limit on export or inverter size beyond the stated loss are not. The weather grid is about 30 km wide, "
    "so local cloud and fog are missed."
)


def ranged(low: float, high: float, unit: str):
    def convert(raw: str) -> float:
        try:
            value = float(raw)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"expected a number, got {raw!r}") from exc
        if not (math.isfinite(value) and low <= value <= high):
            raise argparse.ArgumentTypeError(f"must be from {low:g} to {high:g} {unit}")
        return value
    return convert


def in_new_zealand(lat: float, lon: float) -> bool:
    mainland = -47.6 <= lat <= -33.9 and 166.0 <= lon <= 179.0
    chathams = -44.7 <= lat <= -43.5 and -177.3 <= lon <= -175.8
    return mainland or chathams


def ask(args, bearing: float) -> tuple[str, dict[str, Any]]:
    """One model run. `bearing` is a compass bearing; PVGIS counts from south, west positive."""
    if not in_new_zealand(args.lat, args.lon):
        raise SkillError(2, "coordinates are outside New Zealand; give --lat (negative) and --lon, e.g. --lat=-41.27 --lon=173.28")
    aspect = (bearing % 360) - 180
    query = {
        "lat": args.lat, "lon": args.lon, "peakpower": args.kw, "loss": args.loss, "angle": args.tilt, "aspect": aspect,
        "mountingplace": args.mounting, "usehorizon": 1, "outputformat": "json",
    }
    url = f"{API}?{urllib.parse.urlencode(query)}"
    try:
        text = decode(fetch(url, HOSTS, timeout=30), "PVGIS answer")
    except SkillError as exc:
        # After "slow down", an HTTP 400 says nothing about the point.
        if exc.code == 5 and "HTTP 400" in str(exc) and not getattr(exc.__cause__, "limited", False):
            raise SkillError(2, "PVGIS has no land data at that point; it may be over the sea. Try a point slightly inland") from exc
        sent_to = getattr(exc.__cause__, "refused_redirect", None) or ""
        if re.sub(r"_[a-z]{2}/?$", "", sent_to) == OUT_OF_SERVICE.removesuffix("_en"):
            raise SkillError(5, f"PVGIS is temporarily unavailable. Its notice may say until when: {OUT_OF_SERVICE}") from exc
        raise
    try:
        data = json.loads(text)
        inputs, outputs = data["inputs"], data["outputs"]
        mount = inputs["mounting_system"]["fixed"]
        used = {
            "lat": (inputs["location"]["latitude"], args.lat), "lon": (inputs["location"]["longitude"], args.lon),
            "size": (inputs["pv_module"]["peak_power"], args.kw), "loss": (inputs["pv_module"]["system_loss"], args.loss),
            "tilt": (mount["slope"]["value"], args.tilt),
        }
        turned = abs((mount["azimuth"]["value"] - aspect + 180) % 360 - 180)
        wrong = [name for name, (got, wanted) in used.items() if abs(got - wanted) > 0.6] + (["direction"] if turned > 1.5 else [])  # it reports due north as -179
        if wrong:
            raise SkillError(6, f"schema failure: PVGIS modelled a different {', '.join(wrong)} from the one asked for")
        if outputs_unit(data) != ("kWh/y", "kWh/mo"):
            raise SkillError(6, "schema failure: PVGIS output units changed")
        months = outputs["monthly"]["fixed"]
        totals = outputs["totals"]["fixed"]
        if [row["month"] for row in months] != list(range(1, 13)):
            raise SkillError(6, "schema failure: PVGIS did not return twelve months")
        year = number(totals["E_y"], "yearly output")
        if abs(sum(number(row["E_m"], "monthly output") for row in months) - year) > max(1.0, year * 0.01):
            raise SkillError(6, "schema failure: PVGIS months do not add up to its year")
        weather = inputs["meteo_data"]
        return url, {
            "months": months, "totals": totals,
            "assumptions": {
                "weather_years": f"{weather['year_min']}-{weather['year_max']}",
                "sunlight_data": weather["radiation_db"],
                "hill_shading": "included" if weather["use_horizon"] else "not included",
                "elevation_m": inputs["location"]["elevation"],
                "panel_type": {"c-Si": "crystalline silicon"}.get(inputs["pv_module"]["technology"], inputs["pv_module"]["technology"]),
                "mounting": mount["type"],
                "system_loss_percent": inputs["pv_module"]["system_loss"],
                "total_loss_percent": abs(totals["l_total"]),
            },
        }
    except (ValueError, KeyError, TypeError) as exc:
        raise SkillError(6, f"schema failure: PVGIS answer changed: {type(exc).__name__}: {exc}") from exc


def outputs_unit(data: dict[str, Any]) -> tuple[str, str]:
    outputs = data["meta"]["outputs"]
    return outputs["totals"]["variables"]["E_y"]["units"], outputs["monthly"]["variables"]["E_m"]["units"]


def describe(args, url: str, answer: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_url": url,
        "latest_data": f"weather years {answer['assumptions']['weather_years']}",
        "units": "kilowatt hours, after the stated losses",
        "inputs": {"lat": args.lat, "lon": args.lon, "panel_size_kw": args.kw, "tilt_degrees": args.tilt},
        "assumptions": answer["assumptions"],
        "note": NOTE,
    }


def bearing_of(args) -> tuple[str, float]:
    if args.bearing is not None:
        return f"{args.bearing:g} degrees", args.bearing
    return args.facing, FACINGS[args.facing]


def summary(facing: str, answer: dict[str, Any]) -> dict[str, Any]:
    months, totals = answer["months"], answer["totals"]
    best, worst = (choose(months, key=lambda row: row["E_m"]) for choose in (max, min))
    return {
        "facing": facing,
        "kwh_a_year": round(totals["E_y"]),
        "year_to_year_variation_kwh": round(totals["SD_y"]),
        "kwh_a_day_average": round(totals["E_y"] / 365.25, 1),
        "best_month": MONTHS[best["month"] - 1],
        "best_month_kwh": round(best["E_m"]),
        "worst_month": MONTHS[worst["month"] - 1],
        "worst_month_kwh": round(worst["E_m"]),
    }


SUMMARY_COLUMNS = ("facing", "kwh_a_year", "year_to_year_variation_kwh", "best_month", "best_month_kwh", "worst_month", "worst_month_kwh")


def cmd_estimate(args):
    facing, bearing = bearing_of(args)
    url, answer = ask(args, bearing)
    return [summary(facing, answer)], describe(args, url, answer), SUMMARY_COLUMNS


def cmd_monthly(args):
    facing, bearing = bearing_of(args)
    url, answer = ask(args, bearing)
    rows = [{"month": MONTHS[row["month"] - 1], "kwh": round(row["E_m"]), "kwh_a_day": round(row["E_d"], 1),
             "year_to_year_variation_kwh": round(row["SD_m"])} for row in answer["months"]]
    extra = describe(args, url, answer)
    extra["inputs"]["facing"] = facing
    extra["kwh_a_year"] = round(answer["totals"]["E_y"])
    return rows, extra, ("month", "kwh", "kwh_a_day", "year_to_year_variation_kwh")


def cmd_compare(args):
    rows, url, answer = [], "", {}
    for facing in COMPARED:
        url, answer = ask(args, FACINGS[facing])
        rows.append(summary(facing, answer))
    north = rows[0]["kwh_a_year"]
    for row in rows:
        row["percent_of_north"] = round(100 * row["kwh_a_year"] / north) if north else None
    extra = describe(args, url, answer)
    extra["source_url"] = API
    extra["assumptions"].pop("total_loss_percent")  # differs by direction
    return rows, extra, ("facing", "kwh_a_year", "percent_of_north", "worst_month", "worst_month_kwh")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Solar panel output in New Zealand from the PVGIS model")
    sub = parser.add_subparsers(dest="command", required=True)
    commands = (
        ("estimate", "yearly output, with the best and worst month", cmd_estimate),
        ("monthly", "output for each month", cmd_monthly),
        ("compare-facing", "north, north-east, north-west, east and west side by side (five requests)", cmd_compare),
    )
    for name, text, func in commands:
        item = sub.add_parser(name, help=text)
        item.add_argument("--lat", type=ranged(-90, 90, "degrees"), required=True, help="latitude; use --lat=-41.27")
        item.add_argument("--lon", type=ranged(-180, 180, "degrees"), required=True)
        item.add_argument("--kw", type=ranged(0.1, 1000, "kW"), required=True, help="panel size in kilowatts")
        item.add_argument("--tilt", type=ranged(0, 90, "degrees"), required=True, help="roof slope from flat, e.g. 25")
        if func is not cmd_compare:
            which = item.add_mutually_exclusive_group(required=True)
            which.add_argument("--facing", choices=FACINGS, help="direction the panels face")
            which.add_argument("--bearing", type=ranged(0, 360, "degrees"), help="exact compass bearing: 0 north, 90 east")
        item.add_argument("--loss", type=ranged(0, 60, "percent"), default=14.0, help="wiring, inverter and other losses, percent (PVGIS suggests 14)")
        item.add_argument("--mounting", choices=("free", "building"), default="free",
                          help="free: air can move behind the panels; building: built into the roof with no air gap")
        item.add_argument("--json", action="store_true")
        item.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run("nz-solar-estimate", build_parser(), argv, API, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
