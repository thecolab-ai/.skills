#!/usr/bin/env python3
"""Satellite radar backscatter (VV and VH) of a New Zealand point or paddock from open Sentinel-1 image files."""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from datetime import date, datetime, time, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import boundary  # noqa: E402
import radar  # noqa: E402
import cli_args  # noqa: E402
from source_failures import combine, describe, ranked, with_wait  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PUBLISHER = "Microsoft Planetary Computer (terrain correction by Catalyst), from European Union Copernicus Sentinel-1 data (ESA)"
LICENCE = "CC-BY-4.0. https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-1-rtc"
UNITS = ("gamma0_linear: terrain-corrected gamma nought backscatter as linear power, no unit. gamma0_db: 10 log10 of the mean "
         "linear power. median_db: the middle pixel. vh_vv_ratio_db: vh_gamma0_db minus vv_gamma0_db.")
LIMITS = ("Compare readings only within one relative orbit and direction: another orbit looks from another angle, and that alone changes "
          "the numbers. Rain, wet soil, crop structure, grazing and cultivation all move the signal, and small areas are noisy. "
          "This is not soil moisture, feed or biomass. Dates are New Zealand dates.")
MAX_HA = 1000
MARGIN = .05  # degrees
FIRST_DAY = date(2018, 3, 14)


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def source_meta(latest=None):
    return provenance(radar.SEARCH_URL, PUBLISHER, licence=LICENCE, latest_data=latest)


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
    return datetime.now(radar.NZ).date()


def area_of(args):
    """Returns ((search box, centre, corners), project function, description). The box is MARGIN wider all round, because the
    catalogue's footprints do not match the pixels, and is rounded so that it does not give the area away."""
    if args.boundary:
        if args.lon is not None or args.lat is not None or args.radius is not None:
            raise InputError("use either --boundary, or --lon and --lat with an optional --radius")
        shape = boundary.load(args.boundary)
        described = {"type": "boundary"}
        corners = [p for rings in shape for p in rings[0]]
        west, south, east, north = boundary.bounds(shape)
        if west < 0 < east:
            raise InputError("the boundary crosses the 180 degree line; split it there")

        def project(zone):
            return [[[radar.utm(*p, zone) for p in ring] for ring in rings] for rings in shape]
    else:
        if args.lon is None or args.lat is None:
            raise InputError("give --boundary, or both --lon and --lat")
        lon, lat = args.lon, args.lat
        boundary.check_nz(lon, lat)
        radius = 100.0 if args.radius is None else args.radius
        described = {"type": "circle", "longitude": lon, "latitude": lat, "radius_m": radius}
        reach = radius / 111000
        wide = reach / math.cos(math.radians(lat))
        west, south, east, north = lon - wide, lat - reach, lon + wide, lat + reach
        corners = [(lon, lat), (west, lat), (east, lat), (lon, south), (lon, north)]

        def project(zone):
            return boundary.circle(*radar.utm(lon, lat, zone), radius)
    box = [max(-180, math.floor((west - MARGIN) * 100) / 100), math.floor((south - MARGIN) * 100) / 100,
           min(180, math.ceil((east + MARGIN) * 100) / 100), math.ceil((north + MARGIN) * 100) / 100]
    centre = (west + east) / 2, (south + north) / 2
    plane = project(min(60, int((centre[0] + 180) // 6) + 1))
    boundary.check_simple(plane)
    hectares = boundary.area(plane) / 10000
    if hectares > MAX_HA:
        raise InputError(f"area is {hectares:.0f} ha; the limit is {MAX_HA} ha")
    west, south, east, north = boundary.bounds(plane)
    if (east - west) * (north - south) > 4 * MAX_HA * 10000:
        raise InputError("the parts of this boundary are too far apart; check them separately")
    described["area_ha"] = round(hectares, 2)
    return (box, centre, corners), project, described


def find(place, start, end, args):
    """The satellite passes over New Zealand days start to end inclusive, newest first, the search facts, and
    what ASF's index lists for the same days, to check them against."""
    orbit = args.orbit
    utc = lambda day: datetime.combine(day, time(), radar.NZ).astimezone(timezone.utc)
    stop = utc(end + timedelta(days=1)) - timedelta(seconds=1)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    items = radar.search(place[0], utc(start).strftime(stamp), stop.strftime(stamp))
    groups = radar.passes(items, place[1])
    facts = {"from_date": start.isoformat(), "to_date": end.isoformat(), "images_in_catalogue": len(items), "passes_in_catalogue": len(groups),
             "orbits_in_catalogue": [{"relative_orbit": o, "orbit_direction": d, "passes": len(g)} for (o, d), g in radar.by_orbit(groups).items()]}
    return [g for g in groups if orbit in (None, g[0]["orbit"][0])], facts, look_up(place, utc(start).strftime(stamp), stop.strftime(stamp), args)


def look_up(place, start, end, args):
    """ASF's list of the passes over the area: {"images": [...], "facts": how the check went}."""
    refusal = getattr(args, "index_refusal", None)
    if refusal:  # the index asked us to stop, so do not ask again for the other years
        return {"images": [], "facts": {**radar.INDEX, "status": "could_not_check", **describe(refusal), "requested": False}}
    try:
        images = [i for i in radar.listed(place[0], place[2], start, end) if args.orbit in (None, i["orbit"][0])]
    except radar.SourceError as exc:
        args.index_refusal = exc if exc.limited else None
        return {"images": [], "facts": {**radar.INDEX, "status": "could_not_check", **describe(exc)}}
    return {"images": images, "facts": {**radar.INDEX, "status": "checked", "passes_listed": len({(i["satellite"], i["pass"]) for i in images})}}


def check_index(found, groups, index, orbit=None, only_newer=False):
    """Name the passes that Microsoft's copy lacks; they count as not checked. only_newer: passes missing from
    before the reading that was found do not matter."""
    facts = found["pass_index"] = dict(index["facts"])
    if facts["status"] == "checked":
        missing = radar.not_held([i for i in index["images"] if orbit in (None, i["orbit"])], groups, found["refused"])
        if only_newer and found["readings"]:
            # The index gives the start of an image and the catalogue its middle, seconds apart.
            newest = datetime.fromisoformat(found["readings"][0]["acquired_at"].replace("Z", "+00:00"))
            missing = [m for m in missing if datetime.fromisoformat(m["acquired_at"].replace("Z", "+00:00")) > newest]
        facts["status"] = "passes_missing" if missing else "none_missing"
        found["passes_not_held"] = missing
    if facts["status"] != "none_missing":
        found["partial"] = True
    if facts["status"] != "none_missing" or found["passes_unreadable"] or found["stopped_early"]:
        found["status"] = "partial"
    return found


def gaps(found):
    """What stops these readings being every pass, in words, or an empty list."""
    out = []
    if found["passes_unreadable"]:
        waits = [with_wait(r["failure"]) for r in found["refused"] if r.get("failure", {}).get("retry_after")]
        out.append(f"{found['passes_unreadable']} satellite pass(es) could not be read" + (f": {waits[0]}" if waits else ""))
    if found["passes_unusable"]:
        out.append(f"{found['passes_unusable']} pass(es) had unusable pixel values")
    if found.get("stopped_by"):
        out.append(f"{found['passes_unchecked']} older pass(es) were not checked because the source asked us to stop: {with_wait(found['stopped_by'])}")
    elif found["stopped_early"]:
        out.append(f"{found['passes_unchecked']} older pass(es) were not checked: at most {radar.MAX_PASSES} are read for one question")
    missing = found.get("passes_not_held", [])
    for reasons, words in (((radar.NOT_HELD, radar.SLICE_NOT_HELD), "that ASF lists are missing from Microsoft's copy, so they were not read"),
                           ((radar.NOT_YET,), "are too recent and not available from Microsoft yet"),
                           ((radar.OTHER_MODE,), "were recorded in a radar mode that Microsoft's collection does not hold")):
        some = [m for m in missing if m["reason"] in reasons]
        if some:
            out.append(f"{len(some)} pass(es) {words} (newest {some[0]['nz_date']})")
    if found.get("pass_index", {}).get("status") == "could_not_check":
        out.append(f"completeness could not be confirmed, because ASF's list of passes could not be read: {with_wait(found['pass_index'])}")
    return out


def finish(results, readings, described, args, extra):
    newest = max((r["acquired_at"] for r in readings), default=None)
    meta = {**source_meta(newest), "area": described, "min_valid_share": args.min_valid, "units": UNITS, "limits": LIMITS,
            "checked_against": radar.INDEX, **extra}
    years = sorted({r["acquired_at"][:4] for r in readings})
    if years:
        meta["attribution"] = f"Contains modified Copernicus Sentinel data {', '.join(years)}, processed by Microsoft and Catalyst"
    return result_envelope(results, meta)


def check_period(start, end):
    if start > end:
        raise InputError("the start date is after the end date")
    if end > nz_today():
        raise InputError("the end date is in the future")
    if start < FIRST_DAY:
        raise InputError(f"this skill reads images from {FIRST_DAY}; older ones have false low values near their edges that are not marked")


def latest(args):
    place, project, described = area_of(args)
    end = args.to or nz_today()
    start = end - timedelta(days=args.days - 1)
    check_period(start, end)
    groups, facts, index = find(place, start, end, args)
    result = {**facts, **check_index(radar.scan(groups, project, args.min_valid, 1), groups, index, only_newer=True)}
    readings = result.pop("readings")
    for reading in readings:
        reading["days_before_end_date"] = (end - date.fromisoformat(reading["nz_date"])).days
    if readings and gaps(result):
        # When only the index failed, whether a newer pass exists is not known.
        unread = [g for g in gaps(result) if not g.startswith("completeness")]
        lead = "A newer pass exists that could not be read, so this" if result.get("passes_not_held") else "A newer pass could not be used, so this" if unread else "This"
        result["warning"] = f"{lead} may not be the latest view: {'; '.join(gaps(result))}."
    if readings:  # older passes are irrelevant once one is found
        result.pop("passes_unchecked")
        result.pop("stopped_early")
    return finish(readings, readings, described, args, result)


def history(args):
    place, project, described = area_of(args)
    check_period(args.start, args.to)
    if (args.to - args.start).days > 400:
        raise InputError("history covers up to 400 days at a time")
    groups, facts, index = find(place, args.start, args.to, args)
    result = {**facts, **check_index(radar.scan(groups, project, args.min_valid, args.limit), groups, index)}
    readings = result.pop("readings")
    result["truncated"] = result["passes_unchecked"] > 0
    if result["truncated"]:
        result["warning"] = "Older passes in this period were not checked. Shorten the period, raise --limit or choose one --orbit."
    if readings and gaps(result):
        result["warning"] = " ".join(filter(None, [result.get("warning"), f"INCOMPLETE, readings may be missing: {'; '.join(gaps(result))}."]))
    orbits = {}
    for reading in readings:
        orbits.setdefault((reading["relative_orbit"], reading["orbit_direction"]), []).append(reading)
    rows = [{"relative_orbit": orbit, "orbit_direction": direction, "readings": group} for (orbit, direction), group in sorted(orbits.items())]
    return finish(rows, readings, described, args, {
        **result, "grouping": "Readings are grouped by relative orbit and direction. A difference between groups is the viewing angle, not the ground."})


def same_day(day, year):
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def average(readings, band):
    """Mean of several readings in linear power, or None when any lacks the band."""
    powers = [r[f"{band}_gamma0_linear"] for r in readings]
    return None if not powers or None in powers else sum(powers) / len(powers)


def compare_years(args):
    place, project, described = area_of(args)
    end = args.to or nz_today()
    check_period(end - timedelta(days=args.days - 1), end)
    windows, failures, limited = [], [], None
    refuse = lambda exc: {"status": "could_not_check", "readings": [], "error": {**exc.meta, **describe(exc)}}
    unasked = lambda: {"status": "could_not_check", "readings": [], "error": {**describe(limited), "requested": False}}
    for back in range(args.years + 1):
        stop = same_day(end, end.year - back)
        start = stop - timedelta(days=args.days - 1)
        window = {"year": stop.year, "from_date": start.isoformat(), "to_date": stop.isoformat()}
        if start < FIRST_DAY:
            windows.append((window, {"status": "before_first_date", "readings": []}, {}, None))
        elif limited:
            windows.append((window, unasked(), {}, None))
        else:
            try:
                groups, _, index = find(place, start, stop, args)
                windows.append((window, None, radar.by_orbit(groups), index))
            except radar.SourceError as exc:
                failures.append((str(stop.year), exc))
                limited = exc if exc.limited else None
                windows.append((window, refuse(exc), {}, None))
    rows, everything = [], []
    seen = {o for _, _, groups, _ in windows for o in groups}
    for _, _, groups, index in windows:  # an orbit the copy lacks altogether still gets its row
        seen |= {(m["relative_orbit"], m["orbit_direction"]) for m in radar.not_held(index["images"], [g for some in groups.values() for g in some])} if index else set()
    for orbit in sorted(seen):
        years = []
        for window, trouble, groups, index in windows:
            if trouble or limited:
                years.append({**window, **(trouble or unasked())})
                continue
            try:
                mine = groups.get(orbit, [])
                found = check_index(radar.scan(mine, project, args.min_valid, args.limit), mine, index, orbit)
            except radar.SourceError as exc:
                if exc.code == 2:
                    raise
                # One year that cannot be read does not undo the others.
                failures.append((f"{window['year']} orbit {orbit[0]}", exc))
                limited = exc if exc.limited else None
                years.append({**window, **refuse(exc)})
                continue
            if "stopped_by" in found:  # do not ask again for the other years
                halt = found["stopped_by"]
                limited = radar.SourceError(halt["error"], halt["code"], halt.get("retry_after"), limited=True)
            readings = found["readings"]
            everything += readings
            vv, vh = average(readings, "vv"), average(readings, "vh")
            row = {**window, "readings_used": len(readings), "satellites": sorted({r["satellite"] for r in readings}),
                   "vv_gamma0_db": vv and round(radar.decibels(vv), 2), "vh_gamma0_db": vh and round(radar.decibels(vh), 2),
                   "vh_vv_ratio_db": vv and vh and round(radar.decibels(vh / vv), 2)}
            for band in ("vv", "vh"):
                here, base = row[f"{band}_gamma0_db"], years[0].get(f"{band}_gamma0_db") if years else None
                row[f"{band}_change_db_from_latest_year"] = round(here - base, 2) if here is not None and base is not None else None
            years.append({**row, "truncated": found["passes_unchecked"] > 0, **found})
        rows.append({"relative_orbit": orbit[0], "orbit_direction": orbit[1], "years": years})
    if failures and not everything:
        code, message, retry_after = combine(failures)
        raise radar.SourceError(f"no year could be checked: {message}", code, retry_after, meta={
            **ranked(failures)[0][1].meta, "not_checked": [{"what": name, **exc.meta, **describe(exc)} for name, exc in ranked(failures)]})
    return finish(rows, everything, described, args, {
        "windows": [{**window, "status": trouble["status"] if trouble else "searched", **({"pass_index": index["facts"]} if index else {})}
                    for window, trouble, _, index in windows],
        "partial": bool(failures or limited) or any(index and index["facts"]["status"] == "could_not_check" for _, _, _, index in windows) or any(y.get("partial") for row in rows for y in row["years"]),
        "comparison": "Each year averages, in linear power, up to --limit of its newest readings from one relative orbit in the same calendar window. "
                      "change_db_from_latest_year is that year minus the latest year. Never compare across orbits."})


def parser():
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    one = sub.add_parser("latest", help="the newest radar reading")
    many = sub.add_parser("history", help="readings between two dates, grouped by orbit")
    years = sub.add_parser("compare-years", help="the same weeks in this and earlier years, orbit by orbit")
    for c in (one, many, years):
        c.add_argument("--lon", type=float, help="WGS84 longitude")
        c.add_argument("--lat", type=float, help="WGS84 latitude")
        c.add_argument("--radius", type=number(20, 1700, float), help="circle radius in metres, 20 to 1700; default 100")
        c.add_argument("--boundary", help=f"GeoJSON file with one Polygon or MultiPolygon, up to {MAX_HA} ha")
        c.add_argument("--orbit", type=number(1, 175), help="only this relative orbit, 1 to 175")
        c.add_argument("--min-valid", type=number(.5, 1, float), default=.95, help="share of the area that must have radar data; default 0.95")
        c.add_argument("--json", action="store_true", help="emit machine-readable JSON with provenance")
    one.add_argument("--days", type=number(1, 400), default=60, help="how far back to look; default 60")
    many.add_argument("--from", dest="start", type=nz_day, required=True, help="first New Zealand date")
    many.add_argument("--to", type=nz_day, required=True, help="last New Zealand date")
    many.add_argument("--limit", type=number(1, 60), default=12, help="most readings to return, newest first; default 12")
    years.add_argument("--days", type=number(12, 60), default=28, help="length of the window; default 28")
    years.add_argument("--years", type=number(1, 8), default=2, help="earlier years to include; default 2")
    years.add_argument("--limit", type=number(1, 5), default=2, help="most readings per orbit per year, newest first; default 2")
    for c in (one, years):
        c.add_argument("--to", type=nz_day, help="last New Zealand date; default today")
    return p


def level(r, band):
    return f"{band.upper()} not recorded" if r[f"{band}_gamma0_db"] is None else (
        f"{band.upper()} {r[f'{band}_gamma0_db']:.2f} dB ({r[f'{band}_gamma0_linear']:.4f}; middle pixel {r[f'{band}_median_db']:.2f} dB)")


def line(r):
    ratio = "" if r["vh_vv_ratio_db"] is None else f"  VH/VV {r['vh_vv_ratio_db']:.2f} dB"
    return (f"{r['nz_date']} {r['nz_time']} NZ ({r['acquired_at'][:16]}Z)  {r['satellite']} orbit {r['relative_orbit']} {r['orbit_direction']}  "
            f"{level(r, 'vv')}  {level(r, 'vh')}{ratio}  {r['pixels_used']} of {r['pixels']} pixels"
            + ("  NOTE: a few very bright pixels carry the mean; see the middle pixel" if r["bright_pixels_dominate"] else ""))


def not_used(r):
    return (f"not used: {r['nz_date']}  {r['satellite']} orbit {r['relative_orbit']}  {r['reason'].replace('_', ' ')}"
            + (f"  {with_wait(r['failure'])}" if "failure" in r else ""))


def missing(m):
    words = {radar.NOT_HELD: "ASF lists it, but Microsoft's copy does not hold it", radar.NOT_YET: "too recent, not available from Microsoft yet",
             radar.SLICE_NOT_HELD: "ASF lists an image of this pass over the area, but Microsoft's copy only holds a neighbouring one",
             radar.OTHER_MODE: f"recorded in radar mode {m['mode']}, which Microsoft's collection does not hold"}
    return f"not checked: {m['nz_date']}  {m['satellite']} orbit {m['relative_orbit']} {m['orbit_direction']}  {words[m['reason']]}"


def show(result, command):
    meta = result["meta"]
    print(f"Area {meta['area']['area_ha']} ha, Sentinel-1 terrain-corrected gamma nought, 10 m pixels")
    if command == "compare-years":
        if not result["results"]:
            print("No radar images: " + "; ".join(f"{w['from_date']} to {w['to_date']} {w['status'].replace('_', ' ')}" for w in meta["windows"]))
            for w in meta["windows"]:
                if w.get("pass_index", {}).get("status") == "could_not_check":
                    print(f"INCOMPLETE, {w['from_date']} to {w['to_date']}: completeness could not be confirmed, because ASF's list of passes could not be read: {with_wait(w['pass_index'])}")
        for row in result["results"]:
            print(f"Orbit {row['relative_orbit']} {row['orbit_direction']}")
            for y in row["years"]:
                span = f"  {y['from_date']} to {y['to_date']}: "
                if "error" in y:
                    print(f"{span}COULD NOT CHECK: {with_wait(y['error'])}")
                elif not y["readings"]:
                    print(span + y["status"].replace("_", " "))
                else:
                    both = "  ".join(f"{b.upper()} {y[f'{b}_gamma0_db']:.2f} dB" if y[f"{b}_gamma0_db"] is not None else f"{b.upper()} not recorded" for b in ("vv", "vh"))
                    print(f"{span}{both}  from {len(y['readings'])} reading(s)")
                for r in y["readings"]:
                    print("    " + line(r))
                for r in y.get("refused", []):
                    print("    " + not_used(r))
                for m in y.get("passes_not_held", []):
                    print("    " + missing(m))
                if "refused" in y and gaps(y):
                    print(f"    INCOMPLETE, so this year may miss readings: {'; '.join(gaps(y))}")
    else:
        for row in result["results"]:
            if command == "history":
                print(f"Orbit {row['relative_orbit']} {row['orbit_direction']}")
            for r in row["readings"] if command == "history" else [row]:
                print("  " + line(r))
        if not result["results"]:
            print({"no_usable_image": "No usable image", "no_images": "The catalogue holds no matching images",
                   "partial": "No reading, and some passes could not be checked"}[meta["status"]] + f" from {meta['from_date']} to {meta['to_date']}.")
            if meta["orbits_in_catalogue"]:
                print("Orbits seen here: " + ", ".join(f"{o['relative_orbit']} {o['orbit_direction']} ({o['passes']})" for o in meta["orbits_in_catalogue"]))
        for r in meta["refused"]:
            print("  " + not_used(r))
        for m in meta.get("passes_not_held", []):
            print("  " + missing(m))
        if not result["results"] and gaps(meta):
            print(f"INCOMPLETE: {'; '.join(gaps(meta))}.")
        for words in filter(None, [meta.get("grouping"), meta.get("warning")]):
            print(words)
    print(f"Passes are checked against {meta['checked_against']['publisher']}: {meta['checked_against']['source_url']}")
    print(f"{meta['limits']}\nSource: {meta['source_url']}  {meta['licence']}  {meta.get('attribution', '')}  Retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser(), argv)
        result = {"latest": latest, "history": history, "compare-years": compare_years}[args.command](args)
    except (InputError, boundary.BoundaryError) as exc:
        return fail(argv, 2, str(exc))
    except radar.SourceError as exc:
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
        print(f"nz-satellite-radar: {message}" + (f" (retry after: {retry_after})" if retry_after else ""), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
