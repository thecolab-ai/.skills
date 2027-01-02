#!/usr/bin/env python3
"""Look up GeoNet moment tensor solutions: how the fault moved in New Zealand earthquakes."""
import argparse
import math
import re
from datetime import datetime, timezone

from provenance import add_spatial_arguments
from source import Changed, Invalid, Parser, fetch, iso_date, note_skipped, nztime, positive, rows, run

HOSTS = ("raw.githubusercontent.com",)
URL = "https://raw.githubusercontent.com/GeoNet/data/main/moment-tensor/GeoNet_CMT_solutions.csv"
PUBLISHER = "GeoNet (Earth Sciences New Zealand)"
LICENCE = "Creative Commons Attribution 3.0 New Zealand. Acknowledge GeoNet and its sponsors. DOI 10.21420/MMJ9-CZ67"
EVENT_PAGE = "https://www.geonet.org.nz/earthquake/"
NO_ID = "9999999"
PLANES_NOTE = "The solution gives two possible fault planes. It does not say which one slipped."
MISSING_NOTE = ("Solutions are calculated by hand for selected earthquakes. An earthquake without one here may still "
                "have happened.")
TENSOR = ("Mxx", "Mxy", "Mxz", "Myy", "Myz", "Mzz")
COLUMNS = ("PublicID", "Date", "Latitude", "Longitude", "strike1", "dip1", "rake1", "strike2", "dip2", "rake2",
           "ML", "Mw", "Mo", "CD", "NS", "DC", *TENSOR, "VR", "Tva", "Tpl", "Taz", "Nva", "Npl", "Naz",
           "Pva", "Ppl", "Paz", "Method")


def today():
    return nztime.now().date()


def number(row, key, low, high):
    value = float(row[key])
    if not (math.isfinite(value) and low <= value <= high):
        raise ValueError(f"{key} {row[key]!r} is out of range")
    return int(value) if value.is_integer() and "." not in row[key] else value


def optional(row, key, high):
    """The source writes -1 (n/a) when an outside agency gave no value."""
    return None if row[key].strip() in ("-1", "n/a", "") else number(row, key, 0, high)


def read(row):
    when = datetime.strptime(row["Date"], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    local = when.astimezone(nztime.NZ)
    if local.date() > today():
        raise ValueError("dated in the future")
    event = row["PublicID"].strip()
    if not re.fullmatch(r"\d{4}p\d{6}|\d{4,9}", event):
        raise ValueError("unknown public ID format")
    known = event != NO_ID
    outside = row["NS"].strip() in ("-1", "n/a")
    axis = {name: {"value": float(row[k + "va"]), "plunge_deg": number(row, k + "pl", 0, 90),
                   "azimuth_deg": number(row, k + "az", 0, 360)}
            for name, k in (("tension", "T"), ("null", "N"), ("compression", "P"))}
    return {
        "public_id": event if known else None,
        "time_utc": when.strftime("%Y-%m-%dT%H:%MZ"),
        "time_nz": local.isoformat(timespec="minutes"),
        "latitude": number(row, "Latitude", -90, 90),
        "longitude": number(row, "Longitude", -180, 180),
        "nodal_planes": [{"plane": n, "strike_deg": number(row, f"strike{n}", 0, 360),
                          "dip_deg": number(row, f"dip{n}", 0, 90),
                          "rake_deg": number(row, f"rake{n}", -180, 180)} for n in (1, 2)],
        "centroid_depth_km": number(row, "CD", 0, 800),
        "moment_magnitude_mw": number(row, "Mw", 0, 10),
        "local_magnitude_ml": number(row, "ML", -2, 10),
        "seismic_moment_dyne_cm": number(row, "Mo", 0, 1e32),
        "double_couple_percent": optional(row, "DC", 100),
        "variance_reduction_percent": optional(row, "VR", 100),
        "stations_used": optional(row, "NS", 10000),
        "moment_tensor": {"unit": "1e20 dyne.cm", **{k.lower(): float(row[k]) for k in TENSOR}},
        "axes": {"value_unit": "1e20 dyne.cm", **axis},
        "method": row["Method"],
        "external_agency_solution": outside,
        "event_page": EVENT_PAGE + event if known else None,
    }


def distance_km(lon, lat, r):
    a, b = math.radians(lat), math.radians(r["latitude"])
    half = (math.sin((b - a) / 2) ** 2
            + math.cos(a) * math.cos(b) * math.sin(math.radians(r["longitude"] - lon) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(half))


def load(wanted=None):
    good, skipped = rows(fetch(URL, HOSTS), COLUMNS, read)
    unread = [note for note in skipped if wanted and f"({wanted})" in note]
    if unread and not any(r["public_id"] == wanted for r in good):
        raise Changed(f"the solution for {wanted} is listed but could not be read: {unread[0]}")
    good.sort(key=lambda r: r["time_utc"])
    meta = {"source_url": URL, "latest_data": good[-1]["time_utc"], "notes": [PLANES_NOTE],
            "solutions_in_source": len(good) + len(skipped)}
    note_skipped(meta, skipped)
    return good, meta


def answer(args):
    if args.command == "event":
        wanted = args.public_id.strip().lower()
        if wanted == NO_ID:
            raise Invalid("9999999 is the source's mark for events without an ID. Use search with a date instead")
        if not re.fullmatch(r"\d{4}p\d{6}|\d{4,9}", wanted):
            raise Invalid(f"{args.public_id!r} is not a GeoNet public ID such as 2016p858000 or 3366146")
        good, meta = load(wanted)
        found = [r for r in good if r["public_id"] == wanted]
        if not found:
            meta["notes"] = [f"No solution is listed for {wanted}.", MISSING_NOTE]
        return found, meta
    if args.start and args.end and args.start > args.end:
        raise Invalid("--from is after --to")
    if args.start and args.start > today():
        raise Invalid("--from is in the future")
    if args.radius and not args.near:
        raise Invalid("--radius needs --near LON,LAT")
    good, meta = load()
    if args.near:
        good = [dict(r, distance_km=round(distance_km(*args.near, r), 1)) for r in good]
        good = [r for r in good if r["distance_km"] <= (args.radius or 50)]
    if args.bbox:
        west, south, east, north = args.bbox
        good = [r for r in good if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    picked = [r for r in good if (not args.start or r["time_nz"][:10] >= args.start.isoformat())
              and (not args.end or r["time_nz"][:10] <= args.end.isoformat())
              and (args.min_mw is None or r["moment_magnitude_mw"] >= args.min_mw)]
    if args.sort == "magnitude":
        picked.sort(key=lambda r: (r["moment_magnitude_mw"], r["time_utc"]))
    meta.update(total=len(picked), returned=min(len(picked), args.limit), truncated=len(picked) > args.limit)
    if meta["truncated"]:
        kind = "largest" if args.sort == "magnitude" else "newest"
        meta["notes"].append(f"Showing the {kind} {args.limit} of {len(picked)}. Raise --limit for the rest.")
    asked = [d.isoformat() for d in (args.start, args.end) if d]
    if asked and max(asked) > meta["latest_data"][:10]:
        meta["notes"].append(f"The newest solution is dated {meta['latest_data']}. Later earthquakes may be added.")
    if not picked:
        meta["notes"].append(MISSING_NOTE)
    return picked[::-1][:args.limit], meta


def show(args, results, meta):
    for r in results:
        print(f"{r['public_id'] or 'no ID'}  {r['time_nz']} NZ ({r['time_utc']})  "
              f"Mw {r['moment_magnitude_mw']}  ML {r['local_magnitude_ml']}  centroid depth {r['centroid_depth_km']} km")
        where = f"  at {r['latitude']}, {r['longitude']}"
        print(where + (f"  {r['distance_km']} km away" if "distance_km" in r else ""))
        for p in r["nodal_planes"]:
            print(f"  plane {p['plane']}: strike {p['strike_deg']}°  dip {p['dip_deg']}°  rake {p['rake_deg']}°")
        print(f"  seismic moment {r['seismic_moment_dyne_cm']:.2e} dyne.cm  double couple "
              f"{r['double_couple_percent']}%  method {r['method']}"
              + ("  (solution from an outside agency)" if r["external_agency_solution"] else ""))
        if r["event_page"]:
            print(" ", r["event_page"])
    if not results:
        print("No solutions matched.")


def point(text):
    try:
        lon, lat = (float(v) for v in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--near takes LON,LAT, for example 173.02,-42.69") from exc
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise argparse.ArgumentTypeError("--near takes longitude first, then latitude, in degrees")
    return lon, lat


def size(text):
    try:
        value = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from exc
    if not 0 <= value <= 10:
        raise argparse.ArgumentTypeError("magnitude must be from 0 to 10")
    return value


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    event = sub.add_parser("event", help="one earthquake by GeoNet public ID")
    event.add_argument("public_id", help="for example 2016p858000")
    search = sub.add_parser("search", help="solutions by date, magnitude and area")
    search.add_argument("--from", dest="start", type=iso_date, help="first New Zealand date, YYYY-MM-DD")
    search.add_argument("--to", dest="end", type=iso_date, help="last New Zealand date, YYYY-MM-DD")
    search.add_argument("--min-mw", type=size, help="smallest moment magnitude")
    search.add_argument("--near", type=point, metavar="LON,LAT", help="only epicentres close to this point. Write --near=-178,-30 when the longitude is negative")
    search.add_argument("--radius", type=positive, metavar="KM", help="distance for --near in km (default 50)")
    search.add_argument("--sort", choices=("date", "magnitude"), default="date", help="newest or largest first")
    search.add_argument("--limit", type=positive, default=20, help="records to return (default 20)")
    add_spatial_arguments(search)
    for command in (event, search):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, URL, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
