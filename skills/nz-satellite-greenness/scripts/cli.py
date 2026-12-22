#!/usr/bin/env python3
"""Satellite greenness (NDVI) of a New Zealand point or paddock from open Sentinel-2 image files."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import date, datetime, time, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import boundary  # noqa: E402
import sentinel  # noqa: E402
import cli_args  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PUBLISHER = "European Union Copernicus programme (ESA); catalogue and files hosted by Element 84 and AWS"
LICENCE = ("Copernicus Sentinel data: free, full and open access, commercial use included, with attribution. "
           "https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice")
LIMITS = ("NDVI is an index of green cover from -1 to 1. It is not pasture mass, growth or feed quality, it flattens "
          "out on dense pasture, and it falls after grazing or mowing. Dates are New Zealand dates.")
MAX_HA = 1000
FIRST_YEAR = 2017


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def source_meta(latest=None):
    return provenance(sentinel.SEARCH_URL, PUBLISHER, licence=LICENCE, latest_data=latest)


def number(low, high, kind=int):
    def parse(value):
        try:
            result = kind(value)
            if low <= result <= high:
                return result
        except ValueError:
            pass
        raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
    return parse


def nz_day(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a date like 2026-12-01") from exc


def nz_today():
    return datetime.now(sentinel.NZ).date()


def area_of(args):
    """Returns (search point, project function, description)."""
    if args.boundary:
        if args.lon is not None or args.lat is not None or args.radius is not None:
            raise InputError("use either --boundary, or --lon and --lat with an optional --radius")
        shape = boundary.load(args.boundary)
        lon, lat = boundary.centroid(shape)
        described = {"type": "boundary"}

        def project(zone, south=True):
            return [[[sentinel.utm(*p, zone, south) for p in ring] for ring in rings] for rings in shape]
    else:
        if args.lon is None or args.lat is None:
            raise InputError("give --boundary, or both --lon and --lat")
        lon, lat = args.lon, args.lat
        boundary.check_nz(lon, lat)
        radius = 100.0 if args.radius is None else args.radius
        described = {"type": "circle", "longitude": lon, "latitude": lat, "radius_m": radius}

        def project(zone, south=True):
            return boundary.circle(*sentinel.utm(lon, lat, zone, south), radius)
    plane = project(int((lon + 180) // 6) % 60 + 1)
    boundary.check_simple(plane)
    hectares = boundary.area(plane) / 10000
    if hectares > MAX_HA:
        raise InputError(f"area is {hectares:.0f} ha; the limit is {MAX_HA} ha")
    west, south, east, north = boundary.bounds(plane)
    if (east - west) * (north - south) > 4 * MAX_HA * 10000:
        raise InputError("the parts of this boundary are too far apart; check them separately")
    described["area_ha"] = round(hectares, 2)
    return (lon, lat), project, described


def look(point, project, start, end, args, readings):
    """Search New Zealand days start to end inclusive and check the images."""
    utc = lambda day: datetime.combine(day, time(), sentinel.NZ).astimezone(timezone.utc)
    stop = utc(end + timedelta(days=1)) - timedelta(seconds=1)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    items = sentinel.search(*point, utc(start).strftime(stamp), stop.strftime(stamp))
    groups = sentinel.passes(items)
    result = sentinel.scan(groups, project, args.min_clear, readings, args.max_images)
    result.update(from_date=start.isoformat(), to_date=end.isoformat(), images_in_catalogue=len(items),
                  passes_in_catalogue=len(groups))
    return result


def gaps(found, last=""):
    """What stops these readings being every clear view, in words, or an empty list."""
    waits = [with_wait(f) for r in found["refused"] for f in r.get("failures", []) if f.get("retry_after")]
    out = []
    if found["passes_unreadable"]:
        out.append(f"{found['passes_unreadable']} satellite pass(es) could not be read" + (f": {waits[0]}" if waits else ""))
    if found["passes_unusable"]:
        out.append(f"{found['passes_unusable']} clear pass(es) had unusable pixel values")
    if found.get("stopped_by"):
        out.append(f"{found['passes_unchecked']} older pass(es) were not checked because the source asked us to stop: {with_wait(found['stopped_by'])}")
    elif found["stopped_early"]:
        out.append(f"{found['passes_unchecked']} older pass(es) were not checked: the --max-images cap was reached")
    return out


def finish(results, readings, described, args, extra):
    newest = max((r["acquired_at"] for r in readings), default=None)
    meta = {**source_meta(newest), "area": described, "min_clear_share": args.min_clear, "limits": LIMITS, **extra}
    years = sorted({r["acquired_at"][:4] for r in readings})
    if years:
        meta["attribution"] = f"Contains modified Copernicus Sentinel data {', '.join(years)}"
    return result_envelope(results, meta)


def check_period(start, end):
    if start > end:
        raise InputError("the start date is after the end date")
    if end > nz_today():
        raise InputError("the end date is in the future")
    if start.year < FIRST_YEAR:
        raise InputError(f"the image catalogue starts in {FIRST_YEAR}")


def latest(args):
    point, project, described = area_of(args)
    end = args.to or nz_today()
    start = end - timedelta(days=args.days - 1)
    check_period(start, end)
    result = look(point, project, start, end, args, 1)
    readings = result.pop("readings")
    for reading in readings:
        reading["days_before_end_date"] = (end - date.fromisoformat(reading["nz_date"])).days
    if readings and gaps(result):
        result["warning"] = f"A newer image could not be used, so this may not be the latest clear view: {'; '.join(gaps(result))}."
    if readings:  # older passes are irrelevant once one is found
        result.pop("passes_unchecked")
        result.pop("stopped_early")
    return finish(readings, readings, described, args, result)


def history(args):
    point, project, described = area_of(args)
    check_period(args.start, args.to)
    if (args.to - args.start).days > 400:
        raise InputError("history covers up to 400 days at a time")
    result = look(point, project, args.start, args.to, args, args.limit)
    readings = result.pop("readings")
    result["truncated"] = result["passes_unchecked"] > 0
    if result["truncated"]:
        result["warning"] = "Older images in this period were not checked. Shorten the period or raise --limit or --max-images."
    if readings and gaps(result):
        result["warning"] = " ".join(filter(None, [result.get("warning"), f"INCOMPLETE, clear views may be missing: {'; '.join(gaps(result))}."]))
    return finish(readings, readings, described, args, result)


def same_day(day, year):
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def compare_years(args):
    point, project, described = area_of(args)
    end = args.to or nz_today()
    check_period(end - timedelta(days=args.days - 1), end)
    rows, everything, failures, limited, answered = [], [], [], None, False
    for back in range(args.years + 1):
        stop = same_day(end, end.year - back)
        start = stop - timedelta(days=args.days - 1)
        if start.year < FIRST_YEAR:
            rows.append({"year": stop.year, "from_date": start.isoformat(), "to_date": stop.isoformat(),
                         "status": "before_catalogue", "readings": []})
            continue
        window = {"year": stop.year, "from_date": start.isoformat(), "to_date": stop.isoformat()}
        if limited:
            rows.append({**window, "status": "could_not_check", "readings": [], "error": {**describe(limited), "requested": False}})
            continue
        try:
            found = look(point, project, start, stop, args, args.limit)
        except sentinel.SourceError as exc:
            if exc.code == 2:
                raise
            # One year that cannot be read does not undo the others.
            failures.append((str(stop.year), exc))
            limited = exc if exc.limited else None
            rows.append({**window, "status": "could_not_check", "readings": [], "error": {**exc.meta, **describe(exc)}})
            continue
        answered = True
        if "stopped_by" in found:  # do not ask again for the other years
            limited = sentinel.SourceError(found["stopped_by"]["error"], found["stopped_by"]["code"], found["stopped_by"].get("retry_after"), limited=True)
        readings = found["readings"]
        everything += readings
        middle = round(sentinel.median(sorted(r["ndvi_median"] for r in readings)), 3) if readings else None
        base = rows[0].get("ndvi") if rows else None
        rows.append({"year": stop.year, "ndvi": middle, "change_from_latest_year":
                     round(middle - base, 3) if middle is not None and base is not None else None,
                     "truncated": found["passes_unchecked"] > 0, **found})
    if failures and not answered:
        code, message, retry_after = combine(failures)
        first = ranked(failures)[0][1]
        raise sentinel.SourceError(f"no year could be checked: {message}", code, retry_after, meta={
            **first.meta, "years_not_checked": [{"year": int(year), **exc.meta, **describe(exc)} for year, exc in ranked(failures)]})
    return finish(rows, everything, described, args, {
        "partial": bool(failures) or any(gaps(row) for row in rows if "refused" in row),
        "comparison": "ndvi is the median of the clear readings in the same calendar window of each year; "
                      "change_from_latest_year is that year minus the latest year"})


def parser():
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    one = sub.add_parser("latest", help="date and greenness of the last clear satellite view")
    many = sub.add_parser("history", help="clear readings between two dates")
    years = sub.add_parser("compare-years", help="the same weeks in this and earlier years")
    for c in (one, many, years):
        c.add_argument("--lon", type=float, help="WGS84 longitude")
        c.add_argument("--lat", type=float, help="WGS84 latitude")
        c.add_argument("--radius", type=number(20, 1700, float), help="circle radius in metres, 20 to 1700; default 100")
        c.add_argument("--boundary", help=f"GeoJSON file with one Polygon or MultiPolygon, up to {MAX_HA} ha")
        c.add_argument("--min-clear", type=number(.5, 1, float), default=.8, help="share of the area that must be clear land; default 0.8")
        c.add_argument("--max-images", type=number(1, 100), default=40, help="most images to check (per year in compare-years); default 40")
        c.add_argument("--json", action="store_true", help="emit machine-readable JSON with provenance")
    one.add_argument("--days", type=number(1, 400), default=120, help="how far back to look; default 120")
    many.add_argument("--from", dest="start", type=nz_day, required=True, help="first New Zealand date")
    many.add_argument("--to", type=nz_day, required=True, help="last New Zealand date")
    many.add_argument("--limit", type=number(1, 60), default=12, help="most readings to return; default 12")
    years.add_argument("--days", type=number(7, 60), default=28, help="length of the window; default 28")
    years.add_argument("--years", type=number(1, 8), default=3, help="earlier years to include; default 3")
    years.add_argument("--limit", type=number(1, 10), default=3, help="most readings per year, newest first; default 3")
    for c in (one, years):
        c.add_argument("--to", type=nz_day, help="last New Zealand date; default today")
    return p


def line(r):
    return (f"{r['nz_date']}  NDVI {r['ndvi_median']:.3f}  (middle 80%: {r['ndvi_p10']:.3f} to {r['ndvi_p90']:.3f})  "
            f"{r['clear_share']:.0%} clear  {r['image']}")


def show(result, command):
    meta = result["meta"]
    print(f"Area {meta['area']['area_ha']} ha")
    if command == "compare-years":
        for row in result["results"]:
            print(f"{row['from_date']} to {row['to_date']}: " + (f"NDVI {row['ndvi']:.3f} from {len(row['readings'])} clear readings"
                  if row["readings"] else f"COULD NOT CHECK: {with_wait(row['error'])}" if "error" in row else row["status"].replace("_", " ")
                  + "".join(f"; {r['nz_date']} {r['reason'].replace('_', ' ')}" for r in row.get("refused", []))))
            for r in row["readings"]:
                print("  " + line(r))
            if "refused" in row and gaps(row):
                print(f"  INCOMPLETE, so this year may miss clear views: {'; '.join(gaps(row))}")
    else:
        for r in result["results"]:
            print(line(r))
        if not result["results"]:
            print({"no_clear_image": "No clear image", "no_usable_image": "No usable image (at least one clear view had unreliable pixel values)",
                   "no_images": "The catalogue holds no images",
                   "partial": "No clear image among those checked; " + " and ".join(filter(None, [
                       meta["passes_unchecked"] and f"{meta['passes_unchecked']} satellite pass(es) not checked",
                       meta["passes_unreadable"] and f"{meta['passes_unreadable']} could not be read"]))}[meta["status"]]
                  + f" from {meta['from_date']} to {meta['to_date']}.")
        for r in meta["refused"]:
            print(f"  not used: {r['nz_date']}  {r['reason'].replace('_', ' ')}  {r['image']}" + "".join(f"  {with_wait(f)}" for f in r.get("failures", [])[:1] if f.get("retry_after")))
        if meta.get("warning"):
            print(meta["warning"])
    print(f"{meta['limits']}\nSource: {meta['source_url']}  {meta.get('attribution', '')}  Retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser(), argv)
        result = {"latest": latest, "history": history, "compare-years": compare_years}[args.command](args)
    except (InputError, boundary.BoundaryError) as exc:
        return fail(argv, 2, str(exc))
    except sentinel.SourceError as exc:
        return fail(argv, exc.code, str(exc), exc.retry_after, exc.meta)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(result, args.command)
    return 0


def fail(argv, code, message, retry_after=None, meta=None):
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, {**source_meta(), **(meta or {})}, retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-satellite-greenness: {message}" + (f" (retry after: {retry_after})" if retry_after else ""), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
