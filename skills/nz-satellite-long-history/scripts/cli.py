#!/usr/bin/env python3
"""MODIS greenness and land surface temperature at a New Zealand point, back to 2000."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import modis  # noqa: E402
import cli_args  # noqa: E402
import nztime  # noqa: E402
from nzfetch import NO_WAIT  # noqa: E402
from source_failures import combine, describe, with_wait  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PUBLISHER = "NASA (MODIS land products, LP DAAC); served by the ORNL DAAC TESViS subset service"
LICENCE = ("NASA Earth science data: free and open to use, with a request to cite. "
           "https://earthdata.nasa.gov/earth-observation-data/data-use-policy")
SIZE = {
    "greenness": "One nominal 250 m pixel, about 6 ha (the grid cell is 232 m, 5.4 ha). It usually covers more than one paddock.",
    "temperature": "One nominal 1 km pixel, about 100 ha (the grid cell is 927 m, 86 ha). It covers many paddocks.",
}
LIMITS = {
    "greenness": ("NDVI and EVI are indexes of green cover, not pasture mass, growth or feed quality. Each value is the best view the "
                  "product picked from 16 days, which leans towards the greenest."),
    "temperature": ("This is the temperature of the land surface seen from above, not air temperature. Each value is the average of the "
                    "clear passes in 8 days. Over a lake it is the temperature of the water."),
}
ORBITS = {
    "Terra": ("Series ended: NASA stopped Terra's science data on 1 December 2026. Terra crossed the equator at 10:30 local time until 2020, "
              "then drifted earlier, to 08:32 by November 2026."),
    "Aqua": ("Still collecting in December 2026. Aqua crossed the equator at 13:30 local time until 2021 and has drifted later since; NASA "
             "expected 15:50 by August 2026."),
}
DRIFT = {
    "greenness": "The later or earlier pass means a lower sun and more shadow since the drift began.",
    "temperature": ("The surface warms and cools through the day, so a change since the drift began can come from the pass time alone. "
                    "Compare average_pass_solar_hour before reading a trend."),
}
EDGE_M = 50
UNIT = {"ndvi": "NDVI", "evi": "EVI", "surface_temperature_c": "C", "average_pass_solar_hour": "pass, solar hour"}
WHY = {"no_data": "no value from the source (water, or no usable view)", "not_held": "the service holds nothing for this period",
       "water": "the pixel is mapped as water", "cloud": "cloud", "snow_or_ice": "snow or ice", "quality_too_low": "quality too low",
       "out_of_range": "value outside the valid range"}


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def number(low, high):
    def parse(value):
        try:
            result = int(value)
            if low <= result <= high:
                return result
        except ValueError:
            pass
        raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
    return parse


def nz_day(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a date like 2026-12-01") from exc


def check(args):
    lon, lat = args.lon, args.lat
    if not (math.isfinite(lon) and math.isfinite(lat) and (165 <= lon <= 180 or -180 <= lon <= -175) and -53 <= lat <= -33):
        hint = "; longitude and latitude look swapped" if -53 <= lon <= -33 else ""
        raise InputError(f"{lon}, {lat} is not a WGS84 longitude, latitude in New Zealand{hint}")
    start, end = getattr(args, "start", None), args.to
    if end and end > nztime.now().date():
        raise InputError("the end date is in the future")
    if start and start > (end or nztime.now().date()):
        raise InputError("the start date is after the end date")
    if (start or end or date(2001, 1, 1)) < date(2000, 2, 18):
        raise InputError("the record starts on 18 February 2000")


def span(product, code):
    """First and last New Zealand date a period can hold (Terra's last pass is the next day here)."""
    start = modis.period_start(code)
    return start, start + timedelta(days=product.days - 1 + (product.satellite == "Terra"))


def middle(product, code):
    return modis.period_start(code) + timedelta(days=product.days // 2)


def wanted(product, listed, start, end):
    """Periods to read for these New Zealand dates. An 8-day average belongs to the window that holds its middle day."""
    if product.measure == "temperature":
        return [c for c in listed if start <= middle(product, c) <= end]
    return [c for c in listed if span(product, c)[0] <= end and span(product, c)[1] >= start]


class Series:
    """One satellite's product at the point."""

    def __init__(self, args, product):
        self.args, self.product, self.cell = args, product, None
        self.rows, self.failed = {}, {}
        self.listed = modis.periods(product, args.lon, args.lat)
        self.gaps = modis.not_listed(product, self.listed)

    def read(self, codes):
        layers, failed, cell = modis.read(self.product, self.args.lon, self.args.lat, [c for c in codes if c not in self.rows], self.listed)
        self.failed.update(failed)
        self.cell = self.cell or cell
        for code, found in layers.items():
            self.rows[code] = modis.rows_for(self.product, code, found, self.args.lon)

    def window(self, start, end):
        """What was found for these New Zealand dates, newest first, with everything that was not used."""
        out = {"readings": [], "refused": [], "could_not_read": [], "observed_outside_window": 0}
        for code in reversed(wanted(self.product, self.listed, start, end)):
            if code in self.failed:
                exc = self.failed[code]
                out["could_not_read"].append({**modis._frame(self.product, code), **describe(exc), "requested": exc.requested})
            for row in self.rows.get(code, []):
                if "reason" in row:
                    out["refused"].append(row)
                elif self.product.measure == "greenness" and not start <= self.dated(code, row) <= end:
                    out["observed_outside_window"] += 1
                else:
                    out["readings"].append(row)
        out["not_in_archive"] = [modis.period_start(c).isoformat() for c in wanted(self.product, self.gaps, start, end)]
        return out

    def dated(self, code, row):
        return date.fromisoformat(row["nz_date"]) if row.get("nz_date") else middle(self.product, code)

    def coverage(self, start, end):
        """Why a window can be empty or short when nothing failed."""
        if not self.listed or end < span(self.product, self.listed[0])[0]:
            return "before_archive"
        if start > span(self.product, self.listed[-1])[1]:
            return "after_archive"
        return "part" if start < span(self.product, self.listed[0])[0] or end > span(self.product, self.listed[-1])[1] else "full"

    def about(self):
        p = self.product
        near = self.cell and self.cell["point_to_nearest_edge_m"] <= EDGE_M
        note = {"edge_note": f"The point is {self.cell['point_to_nearest_edge_m']} m from the edge of this pixel, so the pixel next door describes it as well "
                             "and can read quite differently. Use a point well inside the area of interest."} if near else {}
        return {"satellite": p.satellite, "product": p.code, "doi": f"10.5067/MODIS/{p.code}.061", "period_days": p.days,
                "archive_first_period": self.listed and modis.period_start(self.listed[0]).isoformat() or None,
                "archive_last_period": self.listed and modis.period_start(self.listed[-1]).isoformat() or None,
                "pixel": self.cell, **note, "orbit_note": f"{ORBITS[p.satellite]} {DRIFT[p.measure]}"}


def open_series(args):
    """The chosen satellites' series, and those whose list of dates could not be read."""
    series, lost, stop = [], [], None
    for name in ("aqua", "terra") if args.satellite == "both" else (args.satellite,):
        product = modis.PRODUCTS[args.measure, name]
        if stop:
            lost.append((product, modis.SourceError(f"not asked for, because the source had asked us to stop: {stop}", stop.code,
                                                    stop.retry_after or NO_WAIT, url=stop.url, limited=True, requested=False)))
            continue
        try:
            series.append(Series(args, product))
        except modis.SourceError as exc:
            lost.append((product, exc))
            stop = exc if exc.limited else None
    if not series:
        give_up(lost)
    return series, lost


def give_up(failures):
    """Nothing at all could be read."""
    distinct = {(product.code, str(exc)): (product.code, exc) for product, exc in failures}
    code, message, retry_after = combine(list(distinct.values()))
    raise modis.SourceError(message, code, retry_after or NO_WAIT, url=failures[0][1].url)


def finish(args, series, lost, results, windows, extra):
    """The answer with its provenance. `windows` is every window looked at, as (series, window)."""
    failed = [(s.product, s.failed[c]) for s in series for c in s.failed]
    if failed and not any(s.rows for s in series):
        give_up(failed + lost)
    warnings = [f"{p.satellite} {p.code} could not be checked: {with_wait(describe(exc))}" for p, exc in lost]
    for s in series:
        if s.failed:
            first = min(s.failed)
            warnings.append(f"{s.product.satellite} {s.product.code}: {len(s.failed)} of the periods asked for could not be read, first "
                            f"{modis.period_start(first)}: {with_wait(describe(s.failed[first]))}")
    dates = [d for _, w in windows for r in w["readings"] for d in (r.get("clear_utc_dates") or [r.get("observed_utc_date") or r["period_end_utc"]])]
    meta = {**provenance(modis.BASE, PUBLISHER, licence=LICENCE, latest_data=max(dates, default=None)),
            "point": {"longitude": args.lon, "latitude": args.lat}, "measure": args.measure,
            "series": [s.about() for s in series], "partial": bool(failed or lost), **extra,
            "pixels": SIZE[args.measure], "limits": LIMITS[args.measure],
            "citation": "MODIS Collection 6.1 products named under series (each has a DOI), subset by ORNL DAAC TESViS, doi 10.3334/ORNLDAAC/1600"}
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def times(args):
    return (None,) if args.measure == "greenness" else ("day", "night")


def latest(args):
    end = args.to or nztime.now().date()
    start = end - timedelta(days=args.days - 1)
    series, lost = open_series(args)
    results, windows = [], []
    for s in series:
        codes = wanted(s.product, s.listed, start, end)
        while codes:  # newest first, no further back than needed
            s.read(codes[-3:])
            codes = codes[:-3]
            seen = s.window(start, end)["readings"]
            if {r.get("time_of_day") for r in seen} >= set(times(args)) or any(e.limited for e in s.failed.values()):
                break
        found = s.window(start, end)
        found["readings"] = [next(r for r in found["readings"] if r.get("time_of_day") == t) for t in times(args)
                             if any(r.get("time_of_day") == t for r in found["readings"])]
        for row in found["readings"]:
            last = row.get("nz_date") or max(row.get("clear_nz_dates") or [row["period_end_utc"]])
            row["days_before_end_date"] = (end - date.fromisoformat(last)).days
        results += found["readings"]
        windows.append((s, found))
    return finish(args, series, lost, results, windows, {
        "from_date": start.isoformat(), "to_date": end.isoformat(),
        "checked": [{"satellite": s.product.satellite, "product": s.product.code, "archive": s.coverage(start, end),
                     **{k: v for k, v in w.items() if k not in ("readings", "observed_outside_window")}} for s, w in windows]})


def history(args):
    end = args.to or nztime.now().date()
    series, lost = open_series(args)
    windows = []
    for s in series:
        s.read(wanted(s.product, s.listed, args.start, end))
        windows.append((s, s.window(args.start, end)))
    return finish(args, series, lost, [r for _, w in windows for r in w["readings"]], windows, {
        "from_date": args.start.isoformat(), "to_date": end.isoformat(),
        "checked": [{"satellite": s.product.satellite, "product": s.product.code, "archive": s.coverage(args.start, end),
                     "readings": len(w["readings"]), **{k: v for k, v in w.items() if k != "readings"}} for s, w in windows]})


def same_day(day, year):
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def median(values):
    values = sorted(values)
    half = len(values) // 2
    return values[half] if len(values) % 2 else (values[half - 1] + values[half]) / 2


def same_weeks(args):
    series, lost = open_series(args)
    end = args.to
    if end is None:
        ends = [span(s.product, s.listed[-1])[1] for s in series if s.listed]
        end = min(max(ends), nztime.now().date()) if ends else nztime.now().date()
    if args.from_year > end.year:
        raise InputError("--from-year is after the last year")
    frames = {year: (same_day(end, year) - timedelta(days=args.days - 1), same_day(end, year)) for year in range(end.year, args.from_year - 1, -1)}
    results, windows = [], []
    # The pass time is ranged like a reading, because the drift alone can move a temperature outside the earlier range.
    keys = ("ndvi", "evi") if args.measure == "greenness" else ("surface_temperature_c", "average_pass_solar_hour")
    digits = 4 if args.measure == "greenness" else 2
    for s in series:
        s.read({c for start, stop in frames.values() for c in wanted(s.product, s.listed, start, stop)})
        found = {year: s.window(*frame) for year, frame in frames.items()}
        windows += [(s, w) for w in found.values()]
        for when in times(args):
            years = []
            for year, (start, stop) in frames.items():
                mine = {k: [r for r in v if r.get("time_of_day", when) == when] if k in ("readings", "refused") else v for k, v in found[year].items()}
                archive = s.coverage(start, stop)
                status = ("reading" if mine["readings"] else "could_not_check" if mine["could_not_read"] else "none_usable" if mine["refused"]
                          else archive if archive.endswith("_archive") else "no_view_in_window")
                values = {k: [r[k] for r in mine["readings"] if r[k] is not None] for k in keys}
                years.append({"year": year, "from_date": start.isoformat(), "to_date": stop.isoformat(), "status": status, "archive": archive,
                              **{k: round(median(v), digits) if v else None for k, v in values.items()},
                              "incomplete": bool(mine["could_not_read"]), **mine})
            earlier = [y for y in years[1:] if y["status"] == "reading"]
            ranges = {}
            for k in keys:
                have = sorted((y[k], y["year"]) for y in earlier if y[k] is not None)
                ranges[k] = {"lowest": have[0][0], "lowest_year": have[0][1], "median": round(median([v for v, _ in have]), digits),
                             "highest": have[-1][0], "highest_year": have[-1][1], "years": len(have)} if have else None
            results.append({"satellite": s.product.satellite, "product": s.product.code, **({"time_of_day": when} if when else {}),
                            "latest_year": {k: years[0][k] for k in ("year", "from_date", "to_date", "status", "archive", "incomplete", *keys)},
                            "earlier_years": {**ranges, "years_without_a_reading": [y["year"] for y in years[1:] if y["status"] != "reading"
                                                                                  and not y["status"].endswith("_archive")]},
                            "years": years})
    return finish(args, series, lost, results, windows, {
        "from_date": frames[end.year][0].isoformat(), "to_date": end.isoformat(), "window_days": args.days,
        "comparison": "each year's figure is the median of its readings in the same calendar window; earlier_years is the range of those figures"})


def parser():
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    one = sub.add_parser("latest", help="newest usable reading from each satellite")
    many = sub.add_parser("history", help="every reading between two dates")
    years = sub.add_parser("same-weeks", help="the same weeks in every year, with the range of earlier years")
    for c in (one, many, years):
        c.add_argument("--lon", type=float, required=True, help="WGS84 longitude")
        c.add_argument("--lat", type=float, required=True, help="WGS84 latitude")
        c.add_argument("--measure", choices=("greenness", "temperature"), default="greenness", help="default greenness")
        c.add_argument("--satellite", choices=("aqua", "terra", "both"), default="both", help="default both, always as separate series")
        c.add_argument("--json", action="store_true", help="emit machine-readable JSON with provenance")
    one.add_argument("--to", type=nz_day, help="last New Zealand date; default today")
    one.add_argument("--days", type=number(16, 400), default=96, help="how far back to look; default 96")
    many.add_argument("--from", dest="start", type=nz_day, required=True, help="first New Zealand date")
    many.add_argument("--to", type=nz_day, help="last New Zealand date; default today")
    years.add_argument("--to", type=nz_day, help="last New Zealand date of the window; default the end of the newest period in the archive")
    years.add_argument("--days", type=number(16, 92), default=32, help="length of the window; default 32")
    years.add_argument("--from-year", type=number(2000, 2100), default=2000, help="first year; default 2000")
    return p


def line(r):
    note = "" if r["quality"] == "good" else f"  {r['quality']} quality"
    if "ndvi" in r:
        evi = "none" if r["evi"] is None else f"{r['evi']:.3f}"
        when = r["nz_date"] or f"{r['period_start_utc']} to {r['period_end_utc']}, day unknown"
        return f"{when}  NDVI {r['ndvi']:.3f}  EVI {evi}{note}" + "".join(f"  {f.replace('_', ' ')}" for f in r["flags"])
    clear = r["clear_nz_dates"] or r["clear_utc_dates"]
    at = f", passes near {r['average_pass_utc']} UTC" if r["average_pass_utc"] else ""
    return (f"{r['period_start_utc']} to {r['period_end_utc']} {r['time_of_day']:5}  {r['surface_temperature_c']:.1f} C  "
            f"average of {len(clear)} clear{at}, stated error {r['stated_error']}{note}")


def show_gaps(window, indent="  "):
    for r in window["refused"]:
        print(f"{indent}not used: {r['period_start_utc']} {r.get('time_of_day', '')}".rstrip() + f": {WHY[r['reason']]}")
    for r in window["could_not_read"]:
        print(f"{indent}COULD NOT READ: {r['period_start_utc']}: {with_wait(r)}")
    for day in window["not_in_archive"]:
        print(f"{indent}not in the archive: period from {day}")


def show(result, command):
    meta = result["meta"]
    print(f"Point {meta['point']['longitude']}, {meta['point']['latitude']}  {meta['from_date']} to {meta['to_date']} (New Zealand dates)")
    if command == "same-weeks":
        for row in result["results"]:
            keys = [k for k in UNIT if k in row["latest_year"]]
            print(f"\n{row['satellite']} {row['product']} {row.get('time_of_day', '')}".rstrip())
            for k in keys:
                r, now = row["earlier_years"][k], row["latest_year"][k]
                print(f"  {UNIT[k]} {row['latest_year']['year']}: {'no reading' if now is None else now}{' (incomplete)' if row['latest_year']['incomplete'] else ''}; earlier years: " + (
                    f"lowest {r['lowest']} ({r['lowest_year']}), median {r['median']}, highest {r['highest']} ({r['highest_year']}), {r['years']} years" if r else "no readings"))
            for y in row["years"]:
                figures = "  ".join(f"{UNIT[k]} {y[k]}" for k in keys) if y["status"] == "reading" else y["status"].replace("_", " ")
                print(f"  {y['year']}  {figures}  ({len(y['readings'])} readings, {len(y['refused'])} refused)"
                      + ("  INCOMPLETE" if y["incomplete"] else ""))
    else:
        for w in meta["checked"]:
            print(f"\n{w['satellite']} {w['product']}")
            mine = [r for r in result["results"] if r["product"] == w["product"]]
            for r in mine:
                print("  " + line(r))
            if not mine:
                print("  No usable reading." if w["refused"] or w["could_not_read"] else f"  No reading: {w['archive'].replace('_', ' ')}."
                      if w["archive"].endswith("_archive") else "  No reading in these dates.")
            show_gaps(w)
    print()
    for warning in meta.get("warnings", []):
        print(f"PARTIAL: {warning}")
    for s in meta["series"]:
        print(f"{s['satellite']}: archive {s['archive_first_period']} to {s['archive_last_period']} (period starts). {s['orbit_note']}")
        if "edge_note" in s:
            print(f"  NOTE: {s['edge_note']}")
    print(f"{meta['pixels']}\n{meta['limits']}\nSource: {meta['publisher']}, {meta['source_url']}  Retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser(), argv)
        check(args)
        result = {"latest": latest, "history": history, "same-weeks": same_weeks}[args.command](args)
    except InputError as exc:
        return fail(argv, 2, str(exc))
    except modis.SourceError as exc:
        return fail(argv, exc.code, str(exc), exc.retry_after, exc.url)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(result, args.command)
    return 0


def fail(argv, code, message, retry_after=None, url=None):
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url or modis.BASE, PUBLISHER, licence=LICENCE), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-satellite-long-history: {message}" + (f" (retry after: {retry_after})" if retry_after else ""), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
