#!/usr/bin/env python3
"""Projected change in frost, heat, rain and drought at a New Zealand point, from the national 5 km grid."""
from __future__ import annotations

import json
import math
import urllib.parse

from source import Answer, Parser, SkillError, fetch, remember, run

SERVICE = "https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer"
HOSTS = ("arcgis.mfe.govt.nz",)
PUBLISHER = "Ministry for the Environment; projections by NIWA (Earth Sciences New Zealand)"
LICENCE = "Creative Commons Attribution 4.0 International by Ministry for the Environment; credit NIWA. An acceptable use policy also applies (climatedata.environment.govt.nz/acceptable-use-policy.html)."

# name: (source code, plain name, baseline unit, change unit). A winter count is not a yearly one,
# so {each} and {the} name the season that was asked for.
VARIABLES = {
    "frost": [("FD", "frost days {each} (below 0°C)", "days", "days"), ("TNn", "temperature on the coldest day of {the}", "°C", "°C")],
    "heat": [("TX25", "hot days {each} (above 25°C)", "days", "days"), ("TX30", "very hot days {each} (above 30°C)", "days", "days"),
             ("TXx", "temperature on the hottest day of {the}", "°C", "°C"), ("T", "average temperature over {the}", "°C", "°C")],
    "rain": [("PR", "total rainfall {each}", "mm", "%"), ("RR1mm", "rainy days {each} (1 mm or more)", "days", "days"), ("RR25mm", "very rainy days {each} (above 25 mm)", "days", "days"),
             ("R99pVAL", "heavy rainfall (99th percentile day of {the})", "mm", "%")],
    "drought": [("PEDsrad", "potential evapotranspiration deficit over {the}", "mm", "mm"), ("DD1mm", "dry days {each} (below 1 mm)", "days", "days")],
    "growing": [("GDD5", "growing degree days above 5°C over {the}", "GDDs", "GDDs"), ("GDD10", "growing degree days above 10°C over {the}", "GDDs", "GDDs")],
}
PERIODS = ("2021-2040", "2041-2060", "2080-2099")
SCENARIOS = {"low": "ssp126", "middle": "ssp245", "high": "ssp370"}
SEASONS = {"annual": "ANN", "summer": "DJF", "autumn": "MAM", "winter": "JJA", "spring": "SON"}
MONTHS = {"summer": "December to February", "autumn": "March to May", "winter": "June to August", "spring": "September to November"}
BASELINES = ("1995-2014", "1986-2005")
FIELDS = ("variable_name", "variable_units", "base_period", "future_period", "scenario", "annual_or_season", "data_type")


def ask(lat: float, lon: float, codes: list, periods: list, scenarios: list, season: str, baseline: str) -> tuple:
    names = ",".join(f"'{c}'" for c in codes)
    future = " AND ".join((f"future_period IN ({','.join(repr('fp' + p) for p in periods)})", f"scenario IN ({','.join(repr(s) for s in scenarios)})"))
    # Every layer exists for two baselines, so name one or each answer comes back twice.
    where = f"variable_name IN ({names}) AND annual_or_season='{season}' AND base_period='bp{baseline}' AND (data_type='base_data' OR ({future}))"
    url = f"{SERVICE}/identify?" + urllib.parse.urlencode({
        "geometry": json.dumps({"x": lon, "y": lat, "spatialReference": {"wkid": 4326}}), "geometryType": "esriGeometryPoint",
        "mosaicRule": json.dumps({"mosaicMethod": "esriMosaicNone", "where": where}), "returnGeometry": "false",
        "returnCatalogItems": "true", "returnPixelValues": "true", "f": "json"})
    return url, fetch(url, hosts=HOSTS, accept="application/json", expect_json=True, timeout=60, cache_key=url, max_age=30 * 86400)


def parse(body: bytes, codes: list, periods: list, scenarios: list, season: str, baseline: str) -> dict:
    """Pair each pixel value with its catalogue record. Return {(code, period, scenario): (value, unit)}."""
    try:
        data = json.loads(body)
        if "error" in data:
            raise SkillError(5, f"network error: upstream unavailable: the map service said {str(data['error'].get('message'))[:120]!r}")
        items = [f["attributes"] for f in data["catalogItems"]["features"]] if data.get("catalogItems") else []
        values = (data.get("properties") or {}).get("Values", [])
        if not items and data.get("value") == "NoData":
            return {}
        rows = [tuple(item[f] for f in FIELDS) for item in items]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SkillError(6, "source format changed: the map service answer could not be read") from exc
    if not rows or len(rows) != len(values):
        raise SkillError(6, f"source format changed: {len(rows)} layers came back with {len(values)} values")
    out: dict = {}
    for (code, unit, base, period, scenario, when, kind), raw in zip(rows, values):
        if code not in codes or base != f"bp{baseline}" or when != season or kind not in ("base_data", "change_data"):
            raise SkillError(6, "source format changed: the map service returned layers that were not asked for")
        key = (code, None, None) if kind == "base_data" else (code, str(period).removeprefix("fp"), scenario)
        if key in out:
            raise SkillError(6, f"source format changed: {code} came back twice for the same case")
        try:
            value = None if raw == "NoData" else float(raw)
        except (TypeError, ValueError) as exc:
            raise SkillError(6, f"source format changed: unexpected value {raw!r}") from exc
        if value is not None and not math.isfinite(value):
            raise SkillError(6, f"source format changed: unexpected value {raw!r}")
        out[key] = (value, unit)
    for code in {k[0] for k in out}:
        wanted = {(code, None, None), *((code, p, s) for p in periods for s in scenarios)}
        if {k for k in out if k[0] == code} != wanted:
            raise SkillError(6, f"the map service returned only some of the layers for {code}")
    return out


def cmd_point(args) -> Answer:
    if not (-48 <= args.lat <= -34 and 166 <= args.lon <= 179):
        raise SkillError(2, "the grid covers mainland New Zealand: --lat from -48 to -34 and --lon from 166 to 179. Chatham Islands and other offshore islands are not covered.")
    topics = list(VARIABLES) if args.topic == "all" else [args.topic]
    each, the = ("a year", "the year") if args.season == "annual" else (f"each {args.season}", args.season)
    wanted = [(topic, code, plain.format(each=each, the=the), *units) for topic in topics for code, plain, *units in VARIABLES[topic]]
    periods = list(PERIODS) if args.period == "all" else [args.period]
    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    scenarios = [SCENARIOS[n] for n in names]
    season = SEASONS[args.season]
    found: dict = {}
    for topic in topics:  # the service refuses one large request
        part = [v[0] for v in VARIABLES[topic]]
        url, page = ask(args.lat, args.lon, part, periods, scenarios, season, args.baseline)
        found |= parse(page.body, part, periods, scenarios, season, args.baseline)
        remember(url, page)
    if not found:
        raise SkillError(2, f"the source has no {args.season} figures for {args.topic}. Use --season annual.")
    if all(value is None for value, _ in found.values()):
        raise SkillError(2, "no data at this point. It is probably sea, or a coastal cell the land grid leaves out. Try a point slightly inland.")
    results, absent, blank = [], [], []
    for topic, code, plain, base_unit, change_unit in wanted:
        if (code, None, None) not in found:
            absent.append(plain)
            continue
        base, unit = found[code, None, None]
        if base is None:
            blank.append(f"{plain} (baseline)")
        changes = []
        for period in periods:
            for name in names:
                value, got = found[code, period, SCENARIOS[name]]
                if (unit, got) != (base_unit, change_unit):
                    raise SkillError(6, f"source format changed: {code} is now in {unit!r} and {got!r}")
                if value is None:
                    blank.append(f"{plain} ({period}, {name} emissions)")
                changes.append({"period": period, "scenario": f"{name} emissions ({SCENARIOS[name]})", "change": None if value is None else round(value, 2), "unit": change_unit})
        results.append({"topic": topic, "variable": plain, "source_code": code, "season": args.season, "baseline_period": args.baseline,
                        "baseline_value": None if base is None else round(base, 2), "baseline_unit": base_unit, "projected_changes": changes})
    notes = (f"MODELLED PROJECTIONS, NOT FORECASTS. Each figure is a 20-year average, given as the change from {args.baseline}. The baseline value is modelled too, not measured on site.",
             "One value covers a cell of about 5 km by 5 km. It cannot show a frost hollow, a single paddock or a steep height difference.",
             "The source holds a second baseline. Never mix figures from 1995-2014 and 1986-2005.",
             "Each figure is the average of several climate models. The spread between models is not included, so real uncertainty is wider than the gap between scenarios.")
    if args.season != "annual":
        notes += (f"SEASON ONLY: every figure is for {args.season} ({MONTHS[args.season]}), not the whole year.",)
    if absent:
        notes += (f"PARTIAL: the source has no {args.season} figures for {'; '.join(absent)}. Use --season annual.",)
    if blank:
        notes += (f"PARTIAL: the source has no value at this point for {'; '.join(blank)}.",)
    if any(r["source_code"] in ("PR", "R99pVAL") for r in results):
        notes += ("Rainfall changes are percentages of the baseline, not millimetres.",)
    extra = {"point": {"lat": args.lat, "lon": args.lon}, "baseline": args.baseline, "grid": "about 5 km", "complete": not absent and not blank}
    return Answer(results, url if len(topics) == 1 else SERVICE, page.retrieved_at, None, notes, extra)


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    text = "baseline value and projected change at one point"
    command = sub.add_parser("point", help=text, description=text)
    command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    command.add_argument("--lat", type=float, required=True, help="latitude, such as -43.8")
    command.add_argument("--lon", type=float, required=True, help="longitude, such as 171.8")
    command.add_argument("--topic", choices=[*VARIABLES, "all"], required=True)
    command.add_argument("--period", choices=[*PERIODS, "all"], default="2041-2060")
    command.add_argument("--scenario", choices=[*SCENARIOS, "all"], default="all", help="emissions path (default: all three)")
    command.add_argument("--season", choices=list(SEASONS), default="annual")
    command.add_argument("--baseline", choices=BASELINES, default=BASELINES[0], help=f"years the change is measured from (default {BASELINES[0]})")
    command.set_defaults(run=cmd_point)
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), SERVICE, PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
