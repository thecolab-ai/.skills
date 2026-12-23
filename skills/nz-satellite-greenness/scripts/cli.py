#!/usr/bin/env python3
"""Satellite greenness (NDVI) of a New Zealand point or paddock from open Sentinel-2 and Landsat image files."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import date, datetime, time, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import boundary  # noqa: E402
import landsat  # noqa: E402
import sentinel  # noqa: E402
import cli_args  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PUBLISHER = "European Union Copernicus programme (ESA); catalogue and files hosted by Element 84 and AWS"
LICENCE = ("Copernicus Sentinel data: free, full and open access, commercial use included, with attribution. "
           "https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice")
LIMITS = ("NDVI is an index of green cover from -1 to 1. It is not pasture mass, growth or feed quality, it flattens "
          "out on dense pasture, and it falls after grazing or mowing. Dates are New Zealand dates.")
LANDSAT_PUBLISHER = "NASA Harmonized Landsat and Sentinel-2 (HLS) project, LP DAAC; catalogue and files hosted by Microsoft Planetary Computer"
LANDSAT_LICENCE = ("NASA Earthdata policy: free and open use, citation requested. "
                   "https://www.earthdata.nasa.gov/learn/use-data/data-use-policy")
LANDSAT_CREDIT = "NASA HLS Landsat 8/9 surface reflectance, HLSL30 v2.0, https://doi.org/10.5067/HLS/HLSL30.002"
LANDSAT_LIMITS = ("Landsat readings come from whole 30 m pixels adjusted to an overhead view, Sentinel-2 readings from 10 m pixels as "
                  "seen. The two can differ on the same ground, so compare each satellite with itself.")
MAX_HA = 1000
FIRST_YEAR = 2017
LANDSAT_FIRST_YEAR = 2020
SENTINEL, LANDSAT, ALL = "sentinel-2", "landsat", "all"
LABEL = {SENTINEL: "Sentinel-2", LANDSAT: "Landsat"}


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def source_meta(latest=None, source=SENTINEL):
    if source == LANDSAT:
        return provenance(landsat.SEARCH_URL, LANDSAT_PUBLISHER, licence=LANDSAT_LICENCE, latest_data=latest)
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


def home_zone(point):
    return int((point[0] + 180) // 6) % 60 + 1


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
    plane = project(home_zone((lon, lat)))
    boundary.check_simple(plane)
    hectares = boundary.area(plane) / 10000
    if hectares > MAX_HA:
        raise InputError(f"area is {hectares:.0f} ha; the limit is {MAX_HA} ha")
    west, south, east, north = boundary.bounds(plane)
    if (east - west) * (north - south) > 4 * MAX_HA * 10000:
        raise InputError("the parts of this boundary are too far apart; check them separately")
    described["area_ha"] = round(hectares, 2)
    return (lon, lat), project, described


def sources_for(args, point, project, start, end):
    """Which sources to ask, and why any wanted one is left out."""
    wanted, skipped = [SENTINEL, LANDSAT] if args.source == ALL else [args.source], []
    if LANDSAT in wanted:
        whole = len(landsat.whole_pixels(project, home_zone(point)))
        if whole < sentinel.MIN_PIXELS:
            message = f"the area holds only {whole} whole Landsat pixels of {landsat.PIXEL} m; at least {sentinel.MIN_PIXELS} are needed"
            if args.source == LANDSAT:
                raise InputError(message + ". Use --source sentinel-2, which has 10 m pixels")
            skipped.append({"source": LANDSAT, "reason": "too_few_whole_pixels", "message": message, "whole_pixels": whole})
        elif args.source == ALL and start.year < LANDSAT_FIRST_YEAR:
            skipped.append({"source": LANDSAT, "reason": "before_catalogue", "from_date": start.isoformat(),
                            "message": f"Landsat images from before {LANDSAT_FIRST_YEAR} are not in this catalogue"})
    if any(s["reason"] == "too_few_whole_pixels" for s in skipped) or end.year < LANDSAT_FIRST_YEAR and args.source == ALL:
        wanted.remove(LANDSAT)
    return wanted, skipped


def look(point, project, start, end, args, readings, sources, only_newer=False):
    """Search New Zealand days start to end inclusive and check the images. only_newer: passes missing from
    before the reading that was found do not matter."""
    utc = lambda day: datetime.combine(day, time(), sentinel.NZ).astimezone(timezone.utc)
    stop = utc(end + timedelta(days=1)) - timedelta(seconds=1)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    images, groups, failures, landsat_groups = 0, [], [], None
    for name in sources:
        reader = landsat if name == LANDSAT else sentinel
        try:
            items = reader.search(*point, utc(start).strftime(stamp), stop.strftime(stamp))
            passes = reader.passes(items)
            groups += passes
            images += len(items)
            if name == LANDSAT:
                landsat_groups = passes
        except sentinel.SourceError as exc:
            if len(sources) == 1:
                raise
            failures.append((name, exc))  # one source that cannot be searched does not undo the other
    if len(failures) == len(sources):
        raise all_failed(failures)
    if len(sources) > 1:
        groups.sort(key=lambda group: group[0]["taken"], reverse=True)
    result = sentinel.scan(groups, project, args.min_clear, readings, args.max_images)
    result.update(from_date=start.isoformat(), to_date=end.isoformat(), images_in_catalogue=images,
                  passes_in_catalogue=len(groups))
    if failures:
        result["sources_not_searched"] = [{"source": name, **exc.meta, **describe(exc)} for name, exc in failures]
        if not result["readings"]:
            result["status"] = "partial"
    if landsat_groups is not None:
        first = max(start, date(LANDSAT_FIRST_YEAR, 1, 1))  # earlier years are named in sources_skipped
        check_index(result, point, utc(first).strftime(stamp), stop.strftime(stamp), landsat_groups, args, only_newer)
    if LANDSAT in sources:
        result["partial"] = bool(gaps(result))
        if result["partial"] and (failures or result.get("passes_not_held") or result.get("pass_index", {}).get("status") == "could_not_check"
                                  or result["passes_unreadable"] or result["stopped_early"]):
            result["status"] = "partial"
    return result


def check_index(result, point, start, end, groups, args, only_newer):
    """Compare Microsoft's list of Landsat images with NASA's index, and name what is missing."""
    refusal = getattr(args, "index_refusal", None)
    if refusal:  # the index asked us to stop, so do not ask again for the other years
        result["pass_index"] = {**landsat.INDEX, "status": "could_not_check", **describe(refusal), "requested": False}
        return
    try:
        images = landsat.listed(*point, start, end)
    except sentinel.SourceError as exc:
        args.index_refusal = exc if exc.limited else None
        result["pass_index"] = {**landsat.INDEX, "status": "could_not_check", **describe(exc)}
        return
    missing = landsat.not_held(images, groups, result["refused"])
    if only_newer and result["readings"]:
        newest = datetime.fromisoformat(result["readings"][0]["acquired_at"].replace("Z", "+00:00"))
        missing = [m for m in missing if m["taken"] > newest]
    result["pass_index"] = {**landsat.INDEX, "status": "passes_missing" if missing else "none_missing", "images_listed": len(images)}
    result["passes_not_held"] = [{k: v for k, v in m.items() if k != "taken"} for m in missing]


def all_failed(failures):
    code, message, retry_after = combine(failures)
    return sentinel.SourceError(f"no source could be searched: {message}", code, retry_after, meta={
        **ranked(failures)[0][1].meta, "sources_not_searched": [{"source": name, **exc.meta, **describe(exc)} for name, exc in ranked(failures)]})


def gaps(found, last=""):
    """What stops these readings being every clear view, in words, or an empty list."""
    waits = [with_wait(f) for r in found["refused"] for f in r.get("failures", []) if f.get("retry_after")]
    out = [f"{LABEL[f['source']]} could not be searched: {with_wait(f)}" for f in found.get("sources_not_searched", [])]
    if found["passes_unreadable"]:
        out.append(f"{found['passes_unreadable']} satellite pass(es) could not be read" + (f": {waits[0]}" if waits else ""))
    if found["passes_unusable"]:
        out.append(f"{found['passes_unusable']} clear pass(es) had unusable pixel values")
    if found.get("stopped_by"):
        for stop in filter(None, (found["stopped_by"], found.get("also_stopped_by"))):
            out.append(f"some {LABEL[stop['source']]} pass(es) were not checked because the source asked us to stop: {with_wait(stop)}")
    elif found["stopped_early"]:
        out.append(f"{found['passes_unchecked']} older pass(es) were not checked: the --max-images cap was reached")
    missing = found.get("passes_not_held", [])
    late = [m for m in missing if m["reason"] == landsat.NOT_YET]
    if len(missing) > len(late):
        newest = next(m["nz_date"] for m in missing if m not in late)
        out.append(f"{len(missing) - len(late)} Landsat pass(es) that NASA lists are missing from Microsoft's copy, so they were not checked (newest {newest})")
    if late:
        out.append(f"{len(late)} recent Landsat pass(es) are not available from Microsoft yet (newest {late[0]['nz_date']})")
    if found.get("pass_index", {}).get("status") == "could_not_check":
        out.append(f"completeness could not be confirmed, because NASA's list of Landsat passes could not be read: {with_wait(found['pass_index'])}")
    return out


def finish(results, readings, described, args, extra, skipped=()):
    newest = max((r["acquired_at"] for r in readings), default=None)
    meta = {**source_meta(newest, args.source), "source": args.source, "units": "NDVI, an index with no unit", "area": described,
            "min_clear_share": args.min_clear, "limits": LIMITS if args.source == SENTINEL else f"{LIMITS} {LANDSAT_LIMITS}", **extra}
    if args.source == ALL:
        meta["other_source"] = {"source": LANDSAT, **source_meta(source=LANDSAT)}
    if skipped:
        meta["sources_skipped"] = skipped
    if args.source != SENTINEL:
        meta["checked_against"] = landsat.INDEX
    credit, used = [], [r for r in readings if r["satellite"].startswith("landsat")]
    years = sorted({r["acquired_at"][:4] for r in readings if r not in used})
    if years:
        credit.append(f"Contains modified Copernicus Sentinel data {', '.join(years)}")
    if used:
        credit.append(LANDSAT_CREDIT)
    if credit:
        meta["attribution"] = "; ".join(credit)
    if args.source == ALL:  # the envelope describes Sentinel-2, so Landsat readings carry their own source
        for r in used:
            r.update({k: v for k, v in source_meta(source=LANDSAT).items() if k != "source_url"})
    return result_envelope(results, meta)


def check_period(start, end, source):
    if start > end:
        raise InputError("the start date is after the end date")
    if end > nz_today():
        raise InputError("the end date is in the future")
    first = first_year(source)
    if start.year < first:
        raise InputError(f"the image catalogue starts in {first}")


def first_year(source):
    return LANDSAT_FIRST_YEAR if source == LANDSAT else FIRST_YEAR


def latest(args):
    point, project, described = area_of(args)
    end = args.to or nz_today()
    start = end - timedelta(days=args.days - 1)
    check_period(start, end, args.source)
    sources, skipped = sources_for(args, point, project, start, end)
    result = look(point, project, start, end, args, 1, sources, only_newer=True)
    readings = result.pop("readings")
    for reading in readings:
        reading["days_before_end_date"] = (end - date.fromisoformat(reading["nz_date"])).days
    if readings and gaps(result):
        # When only the index failed, whether a newer pass exists is not known.
        unread = [g for g in gaps(result) if not g.startswith("completeness")]
        lead = ("A newer pass exists that could not be read, so this" if result.get("passes_not_held")
                else "A newer image could not be used, so this" if unread else "This")
        result["warning"] = f"{lead} may not be the latest clear view: {'; '.join(gaps(result))}."
    if readings:  # older passes are irrelevant once one is found
        result.pop("passes_unchecked")
        result.pop("stopped_early")
    if args.source == SENTINEL and result["refused"] and len(landsat.whole_pixels(project, home_zone(point))) >= sentinel.MIN_PIXELS:
        result["hint"] = "Newer Sentinel-2 images were not usable. Landsat 8/9 pass on other days: add --source all to check them too."
    return finish(readings, readings, described, args, result, skipped)


def history(args):
    point, project, described = area_of(args)
    check_period(args.start, args.to, args.source)
    if (args.to - args.start).days > 400:
        raise InputError("history covers up to 400 days at a time")
    sources, skipped = sources_for(args, point, project, args.start, args.to)
    result = look(point, project, args.start, args.to, args, args.limit, sources)
    readings = result.pop("readings")
    result["truncated"] = result["passes_unchecked"] > 0
    if result["truncated"]:
        result["warning"] = "Older images in this period were not checked. Shorten the period or raise --limit or --max-images."
    if readings and gaps(result):
        result["warning"] = " ".join(filter(None, [result.get("warning"), f"INCOMPLETE, clear views may be missing: {'; '.join(gaps(result))}."]))
    return finish(readings, readings, described, args, result, skipped)


def same_day(day, year):
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def compare_years(args):
    """Each satellite is compared with itself: with two sources there are two sets of rows."""
    point, project, described = area_of(args)
    end = args.to or nz_today()
    check_period(end - timedelta(days=args.days - 1), end, args.source)
    sources, skipped = sources_for(args, point, project, end, end)
    rows, everything, failures, answered = [], [], [], False
    for source in sources:
        more, readings, failed, reached = years_of(args, point, project, end, source)
        rows += more
        everything += readings
        failures += [(f"{LABEL[source]} {year}" if len(sources) > 1 else year, exc) for year, exc in failed]
        answered = answered or reached
    if failures and not answered:
        code, message, retry_after = combine(failures)
        first = ranked(failures)[0][1]
        raise sentinel.SourceError(f"no year could be checked: {message}", code, retry_after, meta={
            **first.meta, "years_not_checked": [{"year": int(name.split()[-1]), "source": LANDSAT if name.startswith("Landsat") else sources[0],
                                                 **exc.meta, **describe(exc)} for name, exc in ranked(failures)]})
    return finish(rows, everything, described, args, {
        "partial": bool(failures) or any(gaps(row) for row in rows if "refused" in row),
        "comparison": "ndvi is the median of the clear readings in the same calendar window of each year; "
                      "change_from_latest_year is that year minus the latest year"
                      + ("; each source has its own rows and is compared only with itself" if len(sources) > 1 else "")}, skipped)


def years_of(args, point, project, end, source):
    """The rows of one source, newest year first: (rows, readings, failures, whether any year was read)."""
    rows, everything, failures, limited, answered = [], [], [], None, False
    for back in range(args.years + 1):
        stop = same_day(end, end.year - back)
        start = stop - timedelta(days=args.days - 1)
        if start.year < first_year(source):
            rows.append({"year": stop.year, "source": source, "from_date": start.isoformat(), "to_date": stop.isoformat(),
                         "status": "before_catalogue", "readings": []})
            continue
        window = {"year": stop.year, "source": source, "from_date": start.isoformat(), "to_date": stop.isoformat()}
        if limited:
            rows.append({**window, "status": "could_not_check", "readings": [], "error": {**describe(limited), "requested": False}})
            continue
        try:
            found = look(point, project, start, stop, args, args.limit, [source])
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
        rows.append({"year": stop.year, "source": source, "ndvi": middle, "change_from_latest_year":
                     round(middle - base, 3) if middle is not None and base is not None else None,
                     "truncated": found["passes_unchecked"] > 0, **found})
    return rows, everything, failures, answered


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
        c.add_argument("--source", choices=(SENTINEL, LANDSAT, ALL), default=SENTINEL,
                       help="sentinel-2 (10 m pixels, default), landsat (Landsat 8/9, 30 m pixels) or all")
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
            f"{r['clear_share']:.0%} clear  {r['satellite']}, {r['pixels_used']} pixels of {r['pixel_size_m']} m  {r['image']}"
            + (f"  (haze flag on {r['high_aerosol_share']:.0%} of pixels)" if r.get("high_aerosol_share", 0) >= .5 else ""))


def missing_lines(found):
    """One line for each pass that Microsoft's copy lacks."""
    words = {landsat.NOT_HELD: "NASA lists it, but Microsoft's copy does not hold it", landsat.NOT_YET: "too recent, not available from Microsoft yet",
             landsat.TILE_NOT_HELD: "NASA lists a further map tile that may show the rest of the area, but Microsoft's copy does not hold it"}
    return [f"  not checked: {m['nz_date']}  {m['satellite']}  {words[m['reason']]}"
            + (f"  (whole image {m['whole_image_cloud_percent']:.0f}% cloud)" if m["whole_image_cloud_percent"] is not None else "")
            for m in found.get("passes_not_held", [])]


def show(result, command):
    meta = result["meta"]
    print(f"Area {meta['area']['area_ha']} ha")
    if command == "compare-years":
        for row in result["results"]:
            print(f"{LABEL[row['source']]} {row['from_date']} to {row['to_date']}: " + (f"NDVI {row['ndvi']:.3f} from {len(row['readings'])} clear readings"
                  if row["readings"] else f"COULD NOT CHECK: {with_wait(row['error'])}" if "error" in row else row["status"].replace("_", " ")
                  + "".join(f"; {r['nz_date']} {r['reason'].replace('_', ' ')}" for r in row.get("refused", []))))
            for r in row["readings"]:
                print("  " + line(r))
            for text in missing_lines(row):
                print(text)
            if "refused" in row and gaps(row):
                print(f"  INCOMPLETE, so this year may miss clear views: {'; '.join(gaps(row))}")
    else:
        for r in result["results"]:
            print(line(r))
        if not result["results"]:
            print({"no_clear_image": "No clear image", "no_usable_image": "No usable image (at least one clear view had unreliable pixel values)",
                   "no_images": "The catalogue holds no images",
                   "partial": "No clear image among those checked; " + " and ".join(filter(None, [
                       *gaps({**meta, "passes_unreadable": 0, "passes_unusable": 0, "stopped_early": False}),
                       meta["passes_unchecked"] and f"{meta['passes_unchecked']} satellite pass(es) not checked",
                       meta["passes_unreadable"] and f"{meta['passes_unreadable']} could not be read"]))}[meta["status"]]
                  + f" from {meta['from_date']} to {meta['to_date']}.")
        for r in meta["refused"]:
            print(f"  not used: {r['nz_date']}  {r['reason'].replace('_', ' ')}  {r['image']}" + "".join(f"  {with_wait(f)}" for f in r.get("failures", [])[:1] if f.get("retry_after")))
        for text in missing_lines(meta):
            print(text)
        for note in filter(None, (meta.get("warning"), meta.get("hint"))):
            print(note)
    for s in meta.get("sources_skipped", []):
        print(f"{LABEL[s['source']]} not used: {s['message']}.")
    if "checked_against" in meta:
        print(f"Landsat passes are checked against {meta['checked_against']['publisher']}: {meta['checked_against']['source_url']}")
    print(f"{meta['limits']}\nSource: {' and '.join(m['source_url'] for m in (meta, meta.get('other_source')) if m)}  {meta.get('attribution', '')}  Retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = None
    try:
        args = cli_args.parse(parser(), argv)
        result = {"latest": latest, "history": history, "compare-years": compare_years}[args.command](args)
    except (InputError, boundary.BoundaryError) as exc:
        return fail(argv, 2, str(exc))
    except sentinel.SourceError as exc:
        return fail(argv, exc.code, str(exc), exc.retry_after, exc.meta, args.source)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(result, args.command)
    return 0


def fail(argv, code, message, retry_after=None, meta=None, source=SENTINEL):
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, {**source_meta(source=source), **(meta or {})}, retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-satellite-greenness: {message}" + (f" (retry after: {retry_after})" if retry_after else ""), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
