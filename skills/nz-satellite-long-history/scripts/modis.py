"""Read single MODIS pixels from NASA's ORNL DAAC subset service and apply the products' own quality layers. Stdlib only."""
from __future__ import annotations

import math
import pathlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

BASE = "https://modis.ornl.gov/rst/api/v1/"
HOST = "modis.ornl.gov"
TIMEOUT = 90  # the service takes one to four seconds for each period asked for, ten periods a request
MAX_PERIODS = 10  # the service's own limit for one request
PARALLEL = 4
EARTH_RADIUS = 6371007.181  # metres, the sphere of the MODIS sinusoidal grid
FAILED_PERIOD = re.compile(r"modis_date=(A\d{7})")
LAND_WATER = ("shallow ocean", "land", "coastline or lake shore", "shallow inland water", "ephemeral water",
              "deep inland water", "moderate or continental ocean", "deep ocean")
WATER = (0, 3, 5, 6, 7)
LST_ERROR = ("1 K or less", "2 K or less", "3 K or less", "more than 3 K")


class Product(NamedTuple):
    code: str
    satellite: str
    measure: str
    days: int
    cell_m: float


PRODUCTS = {(p.measure, p.satellite.lower()): p for p in (
    Product("MOD13Q1", "Terra", "greenness", 16, 231.656),
    Product("MYD13Q1", "Aqua", "greenness", 16, 231.656),
    Product("MOD11A2", "Terra", "temperature", 8, 926.625),
    Product("MYD11A2", "Aqua", "temperature", 8, 926.625),
)}


class SourceError(Exception):
    def __init__(self, message, code=6, retry_after=None, *, url=None, limited=False, period=None, requested=True):
        super().__init__(message)
        self.code, self.retry_after = code, nzfetch.wait_with(code, retry_after)
        self.url, self.period = url, period
        self.limited = limited  # the source asked us to slow down, so stop asking
        self.requested = requested


def _get(url):
    """The JSON answer, or None when the service says it holds nothing for the time asked."""
    try:
        return nzfetch.fetch_json(url, timeout=TIMEOUT, browser_headers=False, accept="application/json", allowed_hosts={HOST})
    except nzfetch.RateLimited as exc:
        raise SourceError(f"network error: rate limited by {url}", 4, exc.retry_after, url=url, limited=True) from exc
    except nzfetch.Blocked as exc:
        raise SourceError(f"network error: blocked by {url}", 4, exc.retry_after, url=url, limited=exc.limited) from exc
    except nzfetch.FetchError as exc:
        if exc.status == 400 and not exc.limited:
            # The service answers 400 both for "nothing held" and for its own internal failures.
            try:
                said = nzfetch.error_reply(exc).decode("utf-8", "replace").strip().strip('"')
            except Exception:  # the reason could not be read, so it stays an unexplained refusal
                said = ""
            if said.startswith("No data available for time period"):
                return None
            if "failed processing request" in said:
                bad = FAILED_PERIOD.search(said)
                raise SourceError("network error: the service lists this period but could not read it (HTTP 400, 'failed processing request')",
                                  5, nzfetch.NO_WAIT, url=url, period=bad and bad[1]) from exc
            raise SourceError(f"The service refused the request: {said[:200] or 'HTTP 400'} ({url})", 6, url=url) from exc
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        raise SourceError(f"{'network error: ' if code == 5 else ''}{exc}", code, exc.retry_after, url=url, limited=exc.limited) from exc


def period_start(code):
    """A2026321 is day 321 of 2026."""
    start = date(int(code[1:5]), 1, 1) + timedelta(days=int(code[5:]) - 1)
    if start.year != int(code[1:5]):
        raise ValueError(code)
    return start


def periods(product, lon, lat):
    """Every period the archive lists for this point, oldest first."""
    url = f"{BASE}{product.code}/dates?latitude={lat}&longitude={lon}"
    answer = _get(url)
    try:
        listed = [row["modis_date"] for row in answer["dates"]] if answer is not None else []
        if any(period_start(row["modis_date"]).isoformat() != row["calendar_date"] for row in (answer or {}).get("dates", [])):
            raise ValueError("dates disagree")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SourceError("Source schema error: unexpected list of dates", url=url) from exc
    return sorted(set(listed))


def not_listed(product, listed):
    """Periods missing from between the first and last the archive lists (satellite outages)."""
    if not listed:
        return []
    offset = (int(listed[0][5:]) - 1) % product.days + 1
    grid = [f"A{year}{day:03d}" for year in range(int(listed[0][1:5]), int(listed[-1][1:5]) + 1) for day in range(offset, 366, product.days)]
    return sorted({code for code in grid if listed[0] < code < listed[-1]} - set(listed))


def pixel(product, answer, lon, lat):
    """The grid cell the service read, checked to be the one holding the point."""
    west, south, size = float(answer["xllcorner"]), float(answer["yllcorner"]), float(answer["cellsize"])
    x = EARTH_RADIUS * math.radians(lon) * math.cos(math.radians(lat))
    y = EARTH_RADIUS * math.radians(lat)
    if abs(size - product.cell_m) > .1 or (answer["nrows"], answer["ncols"]) != (1, 1):
        raise ValueError("pixel size")
    edge = min(x - west, west + size - x, y - south, south + size - y)
    if edge < -1:
        raise ValueError("pixel does not hold the point")
    centre_lat = math.degrees((south + size / 2) / EARTH_RADIUS)
    centre_lon = math.degrees((west + size / 2) / (EARTH_RADIUS * math.cos(math.radians(centre_lat))))
    return {"centre_longitude": round(centre_lon, 5), "centre_latitude": round(centre_lat, 5), "side_m": round(size, 1),
            "area_ha": round(size * size / 10000, 1), "point_to_nearest_edge_m": max(0, round(edge))}


def _subset(product, lon, lat, codes):
    """({period: {layer: value}}, pixel) for consecutive listed periods. A period the service holds nothing for gives None."""
    url = (f"{BASE}{product.code}/subset?latitude={lat}&longitude={lon}&startDate={codes[0]}&endDate={codes[-1]}"
           "&kmAboveBelow=0&kmLeftRight=0")
    answer = _get(url)
    if answer is None:
        return dict.fromkeys(codes), None
    try:
        cell = pixel(product, answer, lon, lat)
        got = {}
        for row in answer["subset"]:
            (value,) = row["data"]
            if row["modis_date"] not in codes or type(value) is not int:
                raise ValueError("row")
            got.setdefault(row["modis_date"], {})[row["band"].removeprefix("250m_16_days_")] = value
        decode = greenness if product.measure == "greenness" else temperature
        for code, layers in got.items():
            decode(product, code, layers, lon)  # a missing or impossible layer is a changed source, found here
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise SourceError(f"Source schema error: unexpected pixel reply ({type(exc).__name__}: {exc})", url=url) from exc
    if len(got) != len(codes):
        raise SourceError("Source schema error: the reply left out periods that were asked for", url=url)
    return got, cell


def read(product, lon, lat, codes, listed):
    """Read the periods in `codes`. Returns (layers by period, SourceError by period, pixel); every code is in one of the first two."""
    place = {code: i for i, code in enumerate(listed)}
    runs = []
    for code in sorted(codes):
        if runs and len(runs[-1]) < MAX_PERIODS and place[code] == place[runs[-1][-1]] + 1:
            runs[-1].append(code)
        else:
            runs.append([code])
    stop, cells = [], []

    def work(run):
        got, failed, todo = {}, {}, [run]
        while todo:
            part = todo.pop()
            if stop:
                first = stop[0]
                failed.update(dict.fromkeys(part, SourceError(f"not asked for, because the source had asked us to stop: {first}",
                                                              first.code, first.retry_after or nzfetch.NO_WAIT, url=first.url, limited=True, requested=False)))
                continue
            try:
                found, cell = _subset(product, lon, lat, part)
                got.update(found)
                if cell:
                    cells.append(cell)
            except SourceError as exc:
                if exc.limited:
                    stop.append(exc)
                if exc.period in part and len(part) > 1:  # one bad period must not lose its neighbours
                    at = part.index(exc.period)
                    failed[exc.period] = exc
                    todo += [rest for rest in (part[:at], part[at + 1:]) if rest]
                else:
                    failed.update(dict.fromkeys(part, exc))
        return got, failed

    layers, failures = {}, {}
    with ThreadPoolExecutor(PARALLEL) as pool:
        for got, failed in pool.map(work, runs):
            layers.update(got)
            failures.update(failed)
    return layers, failures, cells[0] if cells else None


def _frame(product, code):
    start = period_start(code)
    return {"satellite": product.satellite, "product": product.code, "period_start_utc": start.isoformat(),
            "period_end_utc": (start + timedelta(days=product.days - 1)).isoformat()}


def _refused(row, reason):
    return {**row, "reason": reason, "pixels_used": 0, "pixels_masked": 1}


def greenness(product, code, layers, lon):
    """One 16-day period as a reading, or a refusal with "reason"."""
    ndvi, evi, rank, bits, day = (layers[k] for k in ("NDVI", "EVI", "pixel_reliability", "VI_Quality", "composite_day_of_the_year"))
    row = {**_frame(product, code), "source_quality": {"pixel_reliability": rank, "vi_quality": bits}}
    surface = bits >> 11 & 7
    if ndvi == -3000 or rank == -1 or bits in (-1, 65535):
        return [_refused(row, "no_data")]
    row["surface_class"] = LAND_WATER[surface]
    if surface in WATER:
        return [_refused(row, "water")]
    if rank == 3 or bits & 3 == 2 or bits >> 10 & 1:
        return [_refused(row, "cloud")]
    if rank == 2 or bits >> 14 & 1:
        return [_refused(row, "snow_or_ice")]
    if rank not in (0, 1) or bits & 3 == 3 or bits >> 2 & 15 >= 13:
        return [_refused(row, "quality_too_low")]
    if not -2000 <= ndvi <= 10000:
        return [_refused(row, "out_of_range")]
    start = period_start(code)
    seen = None
    if 1 <= day <= 366:
        # Late-December periods run into January, where the day of the year starts again.
        seen = next((d for y in (start.year, start.year + 1) if 0 <= ((d := date(y, 1, 1) + timedelta(days=day - 1)) - start).days < product.days), None)
    flags = [name for name, on in (("possible_shadow", bits >> 15 & 1), ("high_aerosol", bits >> 6 & 3 == 3),
                                   ("adjacent_cloud", bits >> 8 & 1), ("not_all_land", surface != 1), ("date_unknown", seen is None)) if on]
    # NASA's data day is UTC. Terra passes New Zealand at 19:00 to 24:00 UTC, which is the next day there; Aqua at 01:00 to 07:00.
    local = seen and seen + timedelta(days=product.satellite == "Terra")
    return [{**row, "observed_utc_date": seen and seen.isoformat(), "nz_date": local and local.isoformat(),
             "ndvi": round(ndvi / 10000, 4), "evi": round(evi / 10000, 4) if -2000 <= evi <= 10000 else None,
             "quality": "good" if rank == 0 else "marginal", "flags": flags, "pixels_used": 1, "pixels_masked": 0}]


def temperature(product, code, layers, lon):
    """One 8-day period as a day and a night reading, or refusals."""
    rows = []
    start = period_start(code)
    for name, when in (("Day", "day"), ("Night", "night")):
        value, quality, view, clear = (layers[k] for k in (f"LST_{name}_1km", f"QC_{name}", f"{name}_view_time", f"Clear_sky_{name.lower()}s"))
        row = {**_frame(product, code), "time_of_day": when, "source_quality": {"qc": quality}}
        if value == 0 or quality & 3 >= 2:  # the quality bits only mean something where a value is missing or flagged
            rows.append(_refused(row, "cloud" if quality & 3 == 2 else "no_data"))
            continue
        if not 7500 <= value <= 65535:
            rows.append(_refused(row, "out_of_range"))
            continue
        if quality >> 6 & 3 == 3:
            rows.append(_refused(row, "quality_too_low"))
            continue
        # Bit 0 is the first day. The pass time is local solar time: UTC plus longitude / 15 hours.
        days = [start + timedelta(days=i) for i in range(8) if clear >> i & 1]
        utc = None
        if 0 <= view <= 240:
            minutes = round((view / 10 - lon / 15) % 24 * 60) % 1440
            utc = time(minutes // 60, minutes % 60)
        nz = [datetime.combine(d, utc, timezone.utc).astimezone(nztime.NZ).date().isoformat() for d in days] if utc else []
        rows.append({**row, "clear_utc_dates": [d.isoformat() for d in days], "clear_nz_dates": nz,
                     "average_pass_utc": utc and utc.strftime("%H:%M"), "average_pass_solar_hour": round(view / 10, 1) if utc else None,
                     "surface_temperature_c": round(value * .02 - 273.15, 2), "stated_error": LST_ERROR[quality >> 6 & 3],
                     "quality": "good" if quality & 3 == 0 else "other", "pixels_used": 1, "pixels_masked": 0})
    return rows


def rows_for(product, code, layers, lon):
    """Every row for one period that was read, including one the service turned out to hold nothing for."""
    if layers is None:
        times = ({},) if product.measure == "greenness" else ({"time_of_day": "day"}, {"time_of_day": "night"})
        return [_refused({**_frame(product, code), **extra}, "not_held") for extra in times]
    return (greenness if product.measure == "greenness" else temperature)(product, code, layers, lon)
