"""Parse NOAA station lists, GHCN-Daily CSV and GHCNh hourly files. Missing is never zero."""
from __future__ import annotations

import csv
import io
import json
import math
import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from support import SkillError

STATION_ID = re.compile(r"NZ[A-Za-z0-9_-]{9}")
DAILY_ELEMENTS = {"rain_mm": "PRCP", "temp_max_c": "TMAX", "temp_min_c": "TMIN", "temp_mean_c": "TAVG"}
HOURLY_ELEMENTS = {
    "temperature_c": "temperature",
    "dew_point_c": "dew_point_temperature",
    "relative_humidity_pct": "relative_humidity",
    "wind_speed_ms": "wind_speed",
    "wind_from_direction_deg": "wind_direction",
    "wind_gust_ms": "wind_gust",
    "sea_level_pressure_hpa": "sea_level_pressure",
}
RAIN_PERIODS = {"precipitation": None} | {f"precipitation_{hours}_hour": hours for hours in (3, 6, 9, 12, 15, 18, 21, 24)}
LONGEST_RAIN_PERIOD = timedelta(hours=max(filter(None, RAIN_PERIODS.values())))
# GHCN-Daily readme.txt: quality flags and the measurement flags that change what a rain value means.
DAILY_QUALITY = {
    "D": "failed duplicate check", "G": "failed gap check", "I": "failed internal consistency check",
    "K": "failed streak/frequent-value check", "L": "failed check on length of multiday period",
    "M": "failed megaconsistency check", "N": "failed naught check", "O": "failed climatological outlier check",
    "R": "failed lagged range check", "S": "failed spatial consistency check", "T": "failed temporal consistency check",
    "W": "temperature too warm for snow", "X": "failed bounds check", "Z": "failed an official NOAA investigation",
}
PART_DAY = {"A": "one 6-hour report", "C": "three 6-hour reports", "E": "one 12-hour report"}
# GHCNh documentation, table 3. In these sources code 5 means the value was removed.
REMOVED_CODE_SOURCES = {"220", "221", "222", "223", "347", "348"}


def station_zone(lat: float, lon: float) -> str:
    return "Pacific/Chatham" if lon < 0 and lat < -40 else "Pacific/Auckland"


def _float(text: str, label: str) -> float:
    try:
        value = float(text)
    except (TypeError, ValueError) as exc:
        raise SkillError(6, f"NOAA returned a non-numeric {label}: {text!r}") from exc
    if not math.isfinite(value):
        raise SkillError(6, f"NOAA returned a non-numeric {label}: {text!r}")
    return value


def spans(days: list[str], present: set[str]) -> list[str]:
    """Compress missing dates to 'from/to' spans."""
    found: list[list[str]] = []
    previous = False
    for day in days:
        missing = day not in present
        if missing and previous:
            found[-1][1] = day
        elif missing:
            found.append([day, day])
        previous = missing
    return [first if first == last else f"{first}/{last}" for first, last in found]


def parse_stations(body: bytes, dataset: str) -> list[dict[str, Any]]:
    """Read one page of NOAA's search service and keep New Zealand stations."""
    try:
        payload = json.loads(body)
        results = payload["results"]
        if payload["count"] != len(results):
            raise SkillError(6, f"NOAA listed {payload['count']} {dataset} stations but returned {len(results)}")
        wanted = DAILY_ELEMENTS if dataset == "daily" else HOURLY_ELEMENTS | {"rain": "precipitation"}
        stations = []
        for item in results:
            station = item["stations"][0]
            if not station["id"].startswith("NZ"):
                continue  # Norfolk Island falls inside the search box
            lon, lat = item["location"]["coordinates"]
            available = {entry["id"]: entry for entry in station["dataTypes"]}
            elements = {}
            for output, name in wanted.items():
                entry = available.get(name, {})
                if entry.get("startDate") and entry.get("endDate"):
                    elements[output] = {"from": entry["startDate"][:10], "to": entry["endDate"][:10]}
            stations.append({
                "dataset": dataset, "station": station["id"], "name": station["name"].removesuffix(", NZ"),
                "lat": lat, "lon": lon, "from": item["startDate"][:10], "to": item["endDate"][:10], "elements": elements,
            })
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise SkillError(6, f"NOAA station search format changed: {exc!r}") from exc
    return stations


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    one, two = math.radians(lat1), math.radians(lat2)
    half = math.sin((two - one) / 2) ** 2 + math.cos(one) * math.cos(two) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(half))


def whole_rows(reader: csv.DictReader, body: bytes) -> Iterator[dict[str, str]]:
    """Every line NOAA writes is full and ends the line. Anything else was cut off, and its blanks are not real gaps."""
    for row in reader:
        if None in row or None in row.values():
            raise SkillError(6, "NOAA's file has an incomplete line, so part of it is missing")
        yield row
    if not body.endswith(b"\n"):
        raise SkillError(6, "NOAA's file stops part-way through a line, so part of it is missing")


def parse_daily(body: bytes, station: str, start: date, end: date) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(body.decode("utf-8", "replace")))
    needed = {"STATION", "DATE"} | set(DAILY_ELEMENTS.values())
    absent = needed - set(reader.fieldnames or [])
    if absent:
        raise SkillError(6, f"NOAA daily CSV is missing columns: {', '.join(sorted(absent))}")
    source: dict[str, dict[str, str]] = {}
    for row in whole_rows(reader, body):
        if row["STATION"] != station:
            raise SkillError(6, f"NOAA returned station {row['STATION']!r}, expected {station}")
        source[row["DATE"]] = row

    days = [(start + timedelta(days=offset)).isoformat() for offset in range((end - start).days + 1)]
    if set(source) - set(days):
        raise SkillError(6, "NOAA returned dates outside the range asked for")
    rows = []
    problems: dict[str, list[dict[str, Any]]] = {output: [] for output in DAILY_ELEMENTS}
    part_days: dict[str, str] = {}
    for day in days:
        row: dict[str, Any] = {"date": day}
        notes = []
        for output, name in DAILY_ELEMENTS.items():
            text = (source.get(day, {}).get(name) or "").strip()
            row[output] = None
            if not text:
                continue
            value = _float(text, name)
            if name == "PRCP" and value < 0 or name != "PRCP" and not -60 <= value <= 60:
                raise SkillError(6, f"NOAA returned an impossible {name} of {value} on {day}; its units may have changed")
            flags = (source[day].get(f"{name}_ATTRIBUTES") or "").split(",")
            if len(flags) < 3:
                raise SkillError(6, f"NOAA returned {name} on {day} without its quality flags")
            measured, quality = flags[0].strip(), flags[1].strip()
            reason = None
            if quality:
                reason = DAILY_QUALITY.get(quality, f"failed quality check {quality}")
            elif name == "PRCP" and measured == "H" and value == 0:
                reason = "reported as 0, or rain fell but the amount could not be calculated"
            elif name == "PRCP" and measured in {"I", "P"}:
                reason = "no rain report was received; NOAA presumed zero"
            if reason:
                problems[output].append({"date": day, "reported_value": value, "reason": reason})
                notes.append(f"{output}: {value} reported but not used ({reason})")
                continue
            row[output] = value
            if name == "PRCP" and measured in PART_DAY:
                part_days[day] = PART_DAY[measured]
                notes.append(f"rain_mm covers part of the day only ({PART_DAY[measured]})")
        if notes:
            row["notes"] = notes
        rows.append(row)

    summary: dict[str, Any] = {}
    for output in DAILY_ELEMENTS:
        present = {row["date"]: row[output] for row in rows if row[output] is not None}
        unused = {item["date"] for item in problems[output]}
        entry: dict[str, Any] = {
            "days_with_data": len(present),
            "days_without_data": len(days) - len(present),
            "days_reported_but_not_used": len(unused),
            "dates_without_data": spans(days, set(present)),
            "latest_date": max(present, default=None),
            "reported_but_not_used": problems[output],
        }
        if present:
            if output == "rain_mm":
                entry["total_mm_of_days_with_data"] = round(sum(present.values()), 1)
                entry["days_with_full_day_data"] = len(present) - len(part_days)
                entry["part_day_dates"] = list(part_days)
                if part_days:
                    entry["warning"] = (f"{len(part_days)} of these days have rain for part of the day only, "
                                        "so the total and the highest can be too low")
            else:
                entry["mean_of_days_with_data"] = round(sum(present.values()) / len(present), 1)
            for label, pick in (("lowest", min), ("highest", max)):
                when = pick(present, key=lambda item: present[item])
                entry[label] = {"value": present[when], "date": when}
                if output == "rain_mm" and when in part_days:
                    entry[label]["part_of_day_only"] = part_days[when]
        summary[output] = entry
    if not any(entry["days_with_data"] or entry["reported_but_not_used"] for entry in summary.values()):
        raise SkillError(5, f"NOAA has no daily values for {station} from {start} to {end}. That means unknown, not zero rain")
    return {
        "coverage": {
            "status": "partial" if part_days or any(entry["days_without_data"] for entry in summary.values()) else "complete",
            "days_in_range": len(days),
            "days_with_data": {output: entry["days_with_data"] for output, entry in summary.items()},
            "days_with_rain_for_part_of_the_day": len(part_days),
        },
        "summary": summary,
        "days": rows,
    }


def _failed(code: str, source: str) -> bool:
    """GHCNh: digits 2, 3, 6 and 7 are suspect or erroneous; lower-case letters are failed checks."""
    return code in {"2", "3", "6", "7"} or code.islower() or (code == "5" and source in REMOVED_CODE_SOURCES)


def parse_hourly(bodies: list[bytes], station: str, start: date, end: date) -> dict[str, Any]:
    return join_hourly([read_hourly(body, station, start, end) for body in bodies], station, start, end)


def read_hourly(body: bytes, station: str, start: date, end: date) -> dict[str, Any]:
    """Check one year's whole file. start and end are inclusive local dates; the source files are in UTC."""
    observations: dict[datetime, dict[str, Any]] = {}
    # Reports timed at or after the last midnight whose period reaches back into the range.
    later: dict[datetime, list[dict[str, Any]]] = {}
    name = zone_name = None
    zone = first = last = None
    reader = csv.DictReader(io.StringIO(body.decode("utf-8", "replace")), delimiter="|")
    needed = {"STATION", "Station_name", "DATE", "LATITUDE", "LONGITUDE"} | set(HOURLY_ELEMENTS.values()) | set(RAIN_PERIODS)
    needed |= {f"{item}_Quality_Code" for item in [*HOURLY_ELEMENTS.values(), *RAIN_PERIODS]}
    absent = needed - set(reader.fieldnames or [])
    if absent:
        raise SkillError(6, f"NOAA hourly file is missing columns: {', '.join(sorted(absent)[:5])}")
    for source in whole_rows(reader, body):
        if source["STATION"] != station:
            raise SkillError(6, f"NOAA returned station {source['STATION']!r}, expected {station}")
        if zone is None:
            name = source["Station_name"]
            lat, lon = _float(source["LATITUDE"], "latitude"), _float(source["LONGITUDE"], "longitude")
            zone_name = station_zone(lat, lon)
            zone = ZoneInfo(zone_name)
            first = datetime(start.year, start.month, start.day, tzinfo=zone).astimezone(timezone.utc)
            after = end + timedelta(days=1)
            last = datetime(after.year, after.month, after.day, tzinfo=zone).astimezone(timezone.utc)
        try:
            time = datetime.fromisoformat(source["DATE"]).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError) as exc:
            raise SkillError(6, f"NOAA hourly time format changed: {source['DATE']!r}") from exc
        if not first <= time < last + LONGEST_RAIN_PERIOD:
            continue
        row: dict[str, Any] = {
            "time_utc": time.isoformat().replace("+00:00", "Z"),
            "time_local": time.astimezone(zone).isoformat(timespec="minutes"),
        }
        unused = []

        def read(column: str, label: str) -> float | None:
            text = (source[column] or "").strip()
            if not text:
                return None
            value = _float(text, column)
            if value <= -900:
                return None
            code = (source[f"{column}_Quality_Code"] or "").strip()
            if _failed(code, (source.get(f"{column}_Source_Code") or "").strip()):
                unused.append({"field": label, "reported_value": value, "quality_code": code})
                return None
            return value

        for output, column in HOURLY_ELEMENTS.items():
            row[output] = read(column, output)
        row["rain_reports"] = []
        for column, period in RAIN_PERIODS.items():
            value = read(column, column)
            if value is not None:
                report = {"mm": value, "period_hours": period, "source_field": column}
                measured = (source.get(f"{column}_Measurement_Code") or "").strip()
                if measured:
                    report["measurement_code"] = measured
                row["rain_reports"].append(report)
        if time >= last:
            later[time] = [{"time_local": row["time_local"], **report} for report in row["rain_reports"]
                           if report["period_hours"] and time - timedelta(hours=report["period_hours"]) < last]
            continue
        if unused:
            row["reported_but_not_used"] = unused
        observations[time] = row
    return {"name": name, "zone_name": zone_name, "first": first, "last": last, "observations": observations, "later": later}


def rain_coverage(observations: dict[datetime, dict[str, Any]], later: dict[datetime, list[dict[str, Any]]],
                  first: datetime, last: datetime) -> dict[str, Any]:
    """How much of the range the rain reports speak for. Each covers the hours up to its own time, and they overlap.

    The rain of a day's last hours is in a report timed at or after midnight, so those count too.
    """
    reports = [(time, report["period_hours"]) for time in sorted(observations) for report in observations[time]["rain_reports"]]
    after = [(time, report["period_hours"]) for time in sorted(later) for report in later[time]]
    covered, reached = timedelta(0), first
    for begin, end in sorted((time - timedelta(hours=hours), min(time, last)) for time, hours in reports + after if hours):
        covered += max(end - max(begin, reached), timedelta(0))
        reached = max(reached, end)
    missing = round((last - first - covered).total_seconds() / 3600, 1)
    entry: dict[str, Any] = {
        "reports": len(reports),
        "reports_without_a_stated_period": sum(not hours for _, hours in reports),
        "hours_covered": round(covered.total_seconds() / 3600, 1),
        "hours_not_covered": missing,
        "values_not_used": sum(item["field"] in RAIN_PERIODS for row in observations.values() for item in row.get("reported_but_not_used", [])),
        "reports_after_the_range": [report for time in sorted(later) for report in later[time]],
    }
    if not reports and not after:
        entry["warning"] = "No usable rain report in this range. That means unknown, not dry"
    elif missing:
        entry["warning"] = (f"The rain reports for this range state periods covering {entry['hours_covered']} of its "
                            f"{round((last - first).total_seconds() / 3600, 1)} hours. Rain in the other {missing} is unknown, not zero")
    return entry


def join_hourly(files: list[dict[str, Any]], station: str, start: date, end: date) -> dict[str, Any]:
    """The years' files as one record."""
    observations = {time: row for file in files for time, row in file["observations"].items()}
    later = {time: reports for file in files for time, reports in file["later"].items() if reports}
    name, zone_name, first, last = next(([file[key] for key in ("name", "zone_name", "first", "last")] for file in files if file["name"] is not None), [None] * 4)
    rows = [observations[time] for time in sorted(observations)]
    if not rows and not later:  # a rain report just after the range can still speak for it
        raise SkillError(5, f"NOAA has no hourly observations for {station} from {start} to {end}. That means unknown, not calm or dry")
    hours_in_range = int((last - first).total_seconds() // 3600)
    # Count hours from local midnight, not by UTC hour: Chatham time is 45 minutes off
    # the UTC hour, so one local day touches 25 UTC hours. Elapsed hours also give 23
    # or 25 on the days the clocks change.
    hour_of = {row["time_utc"]: int((time - first).total_seconds() // 3600) for time, row in observations.items()}
    summary: dict[str, Any] = {}
    for output in HOURLY_ELEMENTS:
        present = [row for row in rows if row[output] is not None]
        entry: dict[str, Any] = {
            "hours_with_data": len({hour_of[row["time_utc"]] for row in present}),
            "values_not_used": sum(item["field"] == output for row in rows for item in row.get("reported_but_not_used", [])),
        }
        entry["hours_without_data"] = hours_in_range - entry["hours_with_data"]
        if present and output != "wind_from_direction_deg":
            for label, pick in (("lowest", min), ("highest", max)):
                row = pick(present, key=lambda item: item[output])
                entry[label] = {"value": row[output], "time_local": row["time_local"]}
        summary[output] = entry
    # A calm hour has no direction and a quiet one no gust, so those two never make a record partial.
    short = [output for output, entry in summary.items()
             if entry["hours_without_data"] and output not in ("wind_from_direction_deg", "wind_gust_ms")]
    summary["rain_reports"] = rain = rain_coverage(observations, later, first, last)
    if rain["hours_not_covered"]:
        short.append("rain_reports")
    days = [(start + timedelta(days=offset)).isoformat() for offset in range((end - start).days + 1)]
    return {
        "name": name,
        "time_zone": zone_name,
        "coverage": {
            "status": "partial" if short else "complete",
            "fields_with_hours_missing": short,
            "hours_in_range": hours_in_range,
            "hours_with_an_observation": len({hour_of[row["time_utc"]] for row in rows}),
            "days_without_any_observation": spans(days, {row["time_local"][:10] for row in rows}),
            "first_observation_local": rows[0]["time_local"] if rows else None,
            "last_observation_local": rows[-1]["time_local"] if rows else None,
        },
        "summary": summary,
        "hours": rows,
    }
