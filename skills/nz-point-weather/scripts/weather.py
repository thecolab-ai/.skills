"""Parse MET Norway and NASA POWER responses, plus two published formulas."""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from support import SkillError

FORECAST_FIELDS = {
    # output name: (MET Norway name, unit MET Norway must declare)
    "air_temperature_c": ("air_temperature", "celsius"),
    "dew_point_c": ("dew_point_temperature", "celsius"),
    "relative_humidity_pct": ("relative_humidity", "%"),
    "wind_speed_ms": ("wind_speed", "m/s"),
    "wind_from_direction_deg": ("wind_from_direction", "degrees"),
    "cloud_cover_pct": ("cloud_area_fraction", "%"),
    "air_pressure_sea_level_hpa": ("air_pressure_at_sea_level", "hPa"),
}
HISTORY_FIELDS = {
    # output name: (POWER name, unit POWER must declare)
    "rain_mm": ("PRECTOTCORR", "mm/day"),
    "temp_mean_c": ("T2M", "C"),
    "temp_min_c": ("T2M_MIN", "C"),
    "temp_max_c": ("T2M_MAX", "C"),
    "dew_point_c": ("T2MDEW", "C"),
    "relative_humidity_pct": ("RH2M", "%"),
    "wind_2m_ms": ("WS2M", "m/s"),
    "wind_10m_ms": ("WS10M", "m/s"),
    "solar_mj_m2": ("ALLSKY_SFC_SW_DWN", "MJ/m^2/day"),
    "surface_pressure_kpa": ("PS", "kPa"),
}
NZ_BOXES = ((-48.0, -34.0, 166.0, 179.5), (-44.8, -43.3, -177.5, -175.5))  # mainland and Stewart Island; Chathams
FORECAST_MAX_AGE = timedelta(hours=24)
POWER_START = date(1981, 1, 1)  # in POWER's own solar dates
SOLAR_START = date(1984, 1, 1)  # NASA drops the solar column from an answer that ends before this


def check_point(lat: float, lon: float) -> str:
    """Return the local time zone, or refuse a point outside New Zealand."""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise SkillError(2, "--lat and --lon must be ordinary decimal degrees")
    for index, (south, north, west, east) in enumerate(NZ_BOXES):
        if south <= lat <= north and west <= lon <= east:
            return ("Pacific/Auckland", "Pacific/Chatham")[index]
    hint = " New Zealand latitudes are negative." if lat > 0 else ""
    raise SkillError(2, f"{lat}, {lon} is outside New Zealand (mainland, Stewart Island and Chatham Islands).{hint}")


def _load(body: bytes, source: str) -> dict[str, Any]:
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise SkillError(6, f"{source} did not return JSON; its format may have changed") from exc
    if not isinstance(payload, dict):
        raise SkillError(6, f"{source} returned an unexpected JSON shape")
    return payload


def _number(value: Any, label: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SkillError(6, f"unexpected value for {label}: {value!r}")
    return value


def _utc(text: str) -> datetime:
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("time has no zone")
    return stamp.astimezone(timezone.utc)


def _z(stamp: datetime) -> str:
    return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")


def _covers(rows: list[dict[str, Any]], start: datetime, end: datetime) -> bool:
    """True when the returned rows leave no hour between start and end without a forecast.

    A row stands for the hours its rain amount covers: 1, then 6 in the later
    days. A row missing any value, such as MET Norway's final step, which has no
    period, covers nothing.
    """
    covered_to = start
    for row in sorted(rows, key=lambda row: _utc(row["time_utc"])):
        time = _utc(row["time_utc"])
        if time > covered_to:
            return False
        if None not in row.values():
            covered_to = max(covered_to, time + timedelta(hours=row["precipitation_period_hours"]))
    return covered_to >= end


def parse_forecast(body: bytes, hours: int, zone: str, now: datetime) -> dict[str, Any]:
    payload = _load(body, "MET Norway")
    try:
        meta = payload["properties"]["meta"]
        updated = _utc(meta["updated_at"])
        units = meta["units"]
        steps = [(_utc(step["time"]), step["data"]) for step in payload["properties"]["timeseries"]]
        elevation = payload["geometry"]["coordinates"][2]
        for name, unit in [*FORECAST_FIELDS.values(), ("precipitation_amount", "mm")]:
            if units[name] != unit:
                raise SkillError(6, f"MET Norway now reports {name} in {units[name]!r}, expected {unit!r}")
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise SkillError(6, f"MET Norway forecast format changed: {exc!r}") from exc
    if now - updated > FORECAST_MAX_AGE:
        raise SkillError(5, f"MET Norway's forecast is stale: last updated {_z(updated)}")
    local = ZoneInfo(zone)
    start = now.replace(minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=hours)
    rows = []
    for time, data in steps:
        if not start <= time < end:
            continue
        try:
            instant = data["instant"]["details"]
            row = {"time_utc": _z(time), "time_local": time.astimezone(local).isoformat(timespec="minutes")}
            for output, (name, _) in FORECAST_FIELDS.items():
                row[output] = _number(instant.get(name), name)
            row["precipitation_mm"] = row["precipitation_period_hours"] = None
            for period in (1, 6):  # the shortest period; the two overlap, so never return both
                amount = data.get(f"next_{period}_hours", {}).get("details", {}).get("precipitation_amount")
                if amount is not None:
                    row["precipitation_mm"] = _number(amount, "precipitation_amount")
                    row["precipitation_period_hours"] = period
                    break
        except (KeyError, TypeError, AttributeError) as exc:
            raise SkillError(6, f"MET Norway forecast format changed: {exc!r}") from exc
        rows.append(row)
    if not rows:
        raise SkillError(5, "MET Norway returned no forecast steps for the hours asked")
    if all(row["air_temperature_c"] is None and row["wind_speed_ms"] is None for row in rows):
        raise SkillError(6, "MET Norway steps carry no temperature or wind; the format may have changed")
    return {
        "model_updated_at": _z(updated),
        "grid_elevation_m": elevation,
        "time_zone": zone,
        "requested_hours": hours,
        "coverage": {
            "status": "complete" if _covers(rows, start, end) else "partial",
            "steps": len(rows),
            "first_step_utc": rows[0]["time_utc"],
            "last_step_utc": rows[-1]["time_utc"],
            "steps_without_precipitation": sum(row["precipitation_mm"] is None for row in rows),
        },
        "steps": rows,
    }


def day_range(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def missing_ranges(days: list[str], present: set[str]) -> list[str]:
    """Compress missing dates to 'from/to' spans."""
    spans: list[list[str]] = []
    previous_missing = False
    for day in days:
        missing = day not in present
        if missing and previous_missing:
            spans[-1][1] = day
        elif missing:
            spans.append([day, day])
        previous_missing = missing
    return [first if first == last else f"{first}/{last}" for first, last in spans]


def growing_degree_days(low: float, high: float, base: float) -> float:
    """McMaster and Wilhelm (1997) method 1: daily mean of max and min, less the base, floored at zero."""
    return max((high + low) / 2 - base, 0.0)


def reference_evapotranspiration(
    *, low: float, high: float, dew: float, wind_2m: float, solar: float, pressure: float,
    lat: float, elevation: float, day_of_year: int,
) -> float:
    """FAO-56 Penman-Monteith daily reference evapotranspiration for short grass, mm/day (equation 6)."""
    def saturation(temp: float) -> float:
        return 0.6108 * math.exp(17.27 * temp / (temp + 237.3))

    mean = (low + high) / 2
    supply = (saturation(low) + saturation(high)) / 2
    actual = saturation(dew)
    gamma = 0.000665 * pressure
    slope = 4098 * saturation(mean) / (mean + 237.3) ** 2
    phi = math.radians(lat)
    distance = 1 + 0.033 * math.cos(2 * math.pi * day_of_year / 365)
    declination = 0.409 * math.sin(2 * math.pi * day_of_year / 365 - 1.39)
    sunset = math.acos(-math.tan(phi) * math.tan(declination))
    extra = 24 * 60 / math.pi * 0.0820 * distance * (
        sunset * math.sin(phi) * math.sin(declination) + math.cos(phi) * math.cos(declination) * math.sin(sunset)
    )
    clear = (0.75 + 2e-5 * elevation) * extra
    longwave = 4.903e-9 * ((high + 273.16) ** 4 + (low + 273.16) ** 4) / 2
    longwave *= (0.34 - 0.14 * math.sqrt(actual)) * (1.35 * min(solar / clear, 1.0) - 0.35)
    net = 0.77 * solar - longwave
    top = 0.408 * slope * net + gamma * 900 / (mean + 273) * wind_2m * (supply - actual)
    return max(top / (slope + gamma * (1 + 0.34 * wind_2m)), 0.0)


def parse_history(
    body: bytes, start: date, end: date, *, shift_days: int = 0, lat: float,
    gdd_base: float | None = None, et0: bool = False,
) -> dict[str, Any]:
    """Return one row per calendar day. shift_days converts POWER's solar date to the NZ date."""
    payload = _load(body, "NASA POWER")
    fields = dict(HISTORY_FIELDS)
    try:
        if end - timedelta(days=shift_days) < SOLAR_START and "ALLSKY_SFC_SW_DWN" not in payload["properties"]["parameter"]:
            del fields["solar_mj_m2"]
        fill = payload["header"]["fill_value"]
        zone = payload["header"]["time_standard"]
        elevation = float(payload["geometry"]["coordinates"][2])
        values = payload["properties"]["parameter"]
        units = {name: payload["parameters"][name]["units"] for name, _ in fields.values()}
        sources = [str(item) for item in payload["header"]["sources"]]
        columns = {output: dict(values[fields[output][0]]) if output in fields else {} for output in HISTORY_FIELDS}
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise SkillError(6, f"NASA POWER format changed: {exc!r}") from exc
    if zone != "LST":
        raise SkillError(6, f"NASA POWER answered in time standard {zone!r}, expected local solar time")
    for name, unit in fields.values():
        if units[name] != unit:
            raise SkillError(6, f"NASA POWER now reports {name} in {units[name]!r}, expected {unit!r}")

    rows: list[dict[str, Any]] = []
    for day in day_range(start, end):
        key = (day - timedelta(days=shift_days)).strftime("%Y%m%d")
        row: dict[str, Any] = {"date": day.isoformat()}
        for output, column in columns.items():
            value = _number(column.get(key), output)
            if value is None or value == fill or value <= -900:
                value = None  # missing, never zero
            elif output == "rain_mm" and value < 0:
                raise SkillError(6, f"NASA POWER returned negative rain for {day}")
            row[output] = value
        if gdd_base is not None:
            pair = (row["temp_min_c"], row["temp_max_c"])
            row["growing_degree_days_calculated"] = (
                None if None in pair else round(growing_degree_days(*pair, gdd_base), 2)
            )
        if et0:
            inputs = {
                "low": row["temp_min_c"], "high": row["temp_max_c"], "dew": row["dew_point_c"],
                "wind_2m": row["wind_2m_ms"], "solar": row["solar_mj_m2"], "pressure": row["surface_pressure_kpa"],
            }
            row["reference_evapotranspiration_mm_calculated"] = None if None in inputs.values() else round(
                reference_evapotranspiration(
                    **inputs, lat=lat, elevation=elevation, day_of_year=day.timetuple().tm_yday,
                ), 2)
        rows.append(row)

    days = [row["date"] for row in rows]
    totals = {"rain_mm", "solar_mj_m2", "growing_degree_days_calculated", "reference_evapotranspiration_mm_calculated"}
    summary: dict[str, Any] = {}
    for output in [name for name in rows[0] if name != "date"]:
        present = {row["date"]: row[output] for row in rows if row[output] is not None}
        entry: dict[str, Any] = {
            "days_with_data": len(present),
            "days_missing": len(days) - len(present),
            "missing_dates": missing_ranges(days, set(present)),
            "latest_date": max(present, default=None),
        }
        if present:
            if output in totals:
                entry["total_of_days_with_data"] = round(sum(present.values()), 1)
            else:
                entry["mean_of_days_with_data"] = round(sum(present.values()) / len(present), 2)
            for label, pick in (("lowest", min), ("highest", max)):
                when = pick(present, key=lambda item: present[item])
                entry[label] = {"value": present[when], "date": when}
        summary[output] = entry
    if not any(entry["days_with_data"] for entry in summary.values()):
        raise SkillError(5, f"NASA POWER has no values yet for {start} to {end}; recent days take about 3 to 5 days to appear")
    return {
        "grid_elevation_m": elevation,
        "nasa_input_models": sources,
        "coverage": {
            "status": "partial" if any(entry["days_missing"] for entry in summary.values()) else "complete",
            "days_in_range": len(days),
            "days_with_every_value": sum(None not in row.values() for row in rows),
        },
        "summary": summary,
        "days": rows,
    }
