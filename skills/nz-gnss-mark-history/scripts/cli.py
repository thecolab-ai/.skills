#!/usr/bin/env python3
"""Look up monuments, antennas and receivers at New Zealand GNSS reference marks."""
import argparse
import math
from datetime import date, datetime, timedelta, timezone

from provenance import add_spatial_arguments
from source import Changed, Invalid, Parser, fetch, iso_date, note_skipped, nzfetch, nztime, plain, positive, rows, run

HOSTS = ("raw.githubusercontent.com",)
RAW = "https://raw.githubusercontent.com/GeoNet/delta/main/"
MARKS = RAW + "network/marks.csv"
FILES = {"monuments": RAW + "network/monuments.csv", "antennas": RAW + "install/antennas.csv",
         "receivers": RAW + "install/receivers.csv"}
PUBLISHER = "GeoNet (Earth Sciences New Zealand)"
LICENCE = "Apache License 2.0. Cite GeoNet DELTA, DOI 10.21420/0VY2-C144, and acknowledge GeoNet and its sponsors"
# Network names from GeoNet's network/networks.csv.
NETWORKS = {"CG": "The GeoNet CGPS network", "GN": "The GNS CGPS network", "GT": "LINZ GNSS at tide gauge network",
            "IG": "LINZ IGS CGPS Network", "LI": "The LINZ national CGPS network",
            "SA": "The Southern Alps CGPS network", "XX": "Temporary sites"}
RECORD_NOTE = "This is GeoNet's installation record. It does not show if a station is working or sending data now."
UNIT_NOTE = ("GeoNet states no unit for ground_relationship and foundation_depth. A foundation depth of 0 can mean "
             "it was not recorded.")


def today():
    return nztime.now().date()


def period(row):
    start = datetime.strptime(row["Start Date"], "%Y-%m-%dT%H:%M:%SZ")
    ends = None if row["End Date"].startswith("9999") else datetime.strptime(row["End Date"], "%Y-%m-%dT%H:%M:%SZ")
    if ends and ends < start:
        raise ValueError("period ends before it starts")
    return {"from_utc": row["Start Date"], "to_utc": row["End Date"] if ends else None}


def number(row, key, low=-20000, high=20000):
    value = float(row[key])
    if not (math.isfinite(value) and low <= value <= high):
        raise ValueError(f"{key} {row[key]!r} is out of range")
    return value


def named(row, *keys):
    for key in keys:
        if not row[key].strip():
            raise ValueError(f"{key} is blank")


def read_mark(row):
    named(row, "Mark", "Name", "Datum")
    return {"mark": row["Mark"], "name": row["Name"], "network": row["Network"],
            "network_name": NETWORKS.get(row["Network"]), "igs_station": row["Igs"] == "yes",
            "latitude": number(row, "Latitude", -90, 90), "longitude": number(row, "Longitude", -180, 180),
            "elevation_m": number(row, "Elevation"), "datum": row["Datum"], **period(row)}


def read_monument(row):
    named(row, "Mark", "Type")
    return {"mark": row["Mark"], "monument_type": row["Type"], "mark_type": row["Mark Type"],
            "ground_relationship": number(row, "Ground Relationship"), "foundation_type": row["Foundation Type"],
            "foundation_depth": number(row, "Foundation Depth"), "domes_number": row["Domes Number"] or None,
            "bedrock": row["Bedrock"] or None, "geology": row["Geology"] or None, **period(row)}


def read_antenna(row):
    named(row, "Mark", "Model")
    return {"mark": row["Mark"], "make": row["Make"], "model": row["Model"], "serial": row["Serial"],
            "height_above_mark_m": number(row, "Height", -100, 100), "offset_north_m": number(row, "North", -100, 100),
            "offset_east_m": number(row, "East", -100, 100), "azimuth_deg": number(row, "Azimuth", -360, 360),
            **period(row)}


def read_receiver(row):
    named(row, "Mark", "Model")
    return {"mark": row["Mark"], "make": row["Make"], "model": row["Model"], "serial": row["Serial"], **period(row)}


SPAN = ("Start Date", "End Date")
READERS = {"monuments": (read_monument, ("Mark", "Domes Number", "Mark Type", "Type", "Ground Relationship",
                                         "Foundation Type", "Foundation Depth", "Bedrock", "Geology", *SPAN)),
           "antennas": (read_antenna, ("Mark", "Make", "Model", "Serial", "Height", "North", "East", "Azimuth", *SPAN)),
           "receivers": (read_receiver, ("Mark", "Make", "Model", "Serial", *SPAN))}


def marks():
    good, skipped = rows(fetch(MARKS, HOSTS), ("Mark", "Network", "Igs", "Name", "Latitude", "Longitude", "Elevation",
                                               "Datum", *SPAN), read_mark, "Mark")
    good.sort(key=lambda r: (r["mark"], r["from_utc"]))
    return good, [f"marks {s}" for s in skipped]


def on_day(records, day):
    """Records in force at any time during that UTC day."""
    if not day:
        return records
    start = f"{day.isoformat()}T00:00:00Z"
    end = f"{(day + timedelta(days=1)).isoformat()}T00:00:00Z"
    return [r for r in records if r["from_utc"] < end and (r["to_utc"] is None or r["to_utc"] > start)]


def one_mark(args):
    if args.date and args.date > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise Invalid(f"{args.date} is in the future. This is a record of past and present equipment")
    code = args.mark.strip().upper()
    held, skipped = marks()
    places = [r for r in held if r["mark"] == code]
    if not places and any(f"({code})" in note for note in skipped):
        raise Changed(f"the entry for {code} could not be read: " + "; ".join(skipped))
    if not places:
        near = sorted({f"{r['mark']} ({r['name']})" for r in held if plain(args.mark) in plain(r["name"])})
        hint = " Did you mean " + ", ".join(near[:8]) + "?" if near else " Use the marks command to find one."
        raise Invalid(f"no GNSS mark {args.mark!r} in GeoNet's file.{hint}")
    record = {"mark": code, "name": places[-1]["name"], "network": places[-1]["network"],
              "network_name": places[-1]["network_name"], "igs_station": places[-1]["igs_station"],
              "positions": on_day([{k: r[k] for k in ("latitude", "longitude", "elevation_m", "datum", "from_utc", "to_utc")}
                                   for r in places], args.date)}
    notes, missing, newest = [RECORD_NOTE, UNIT_NOTE], [], []
    for part, url in FILES.items():
        read, columns = READERS[part]
        try:
            found, left_out = rows(fetch(url, HOSTS), columns, read, "Mark")
        except nzfetch.FetchError as exc:
            record[part] = None
            missing.append(part)
            notes.insert(0, f"PARTIAL: could not read the {part} file: {exc}")
            continue
        skipped += [f"{part} {s}" for s in left_out]
        mine = sorted((r for r in found if r["mark"] == code), key=lambda r: r["from_utc"])
        newest += [r["from_utc"] for r in mine]
        mine = on_day(mine, args.date)
        for r in mine:
            del r["mark"]
        record[part] = mine
        unread = [note for note in left_out if f"({code})" in note]
        if unread:
            notes.insert(0, f"PARTIAL: {len(unread)} of the {part} records for {code} could not be read. See skipped.")
            if not mine:
                record[part] = None
                missing.append(part)
        elif not mine:
            notes.append(f"No {part} are recorded for {code}" + (f" on {args.date}." if args.date else "."))
    if not record["positions"]:
        notes.append(f"{code} is not listed as a mark on {args.date}. Its record runs {span(places[0])}"
                     + (f" and {span(places[-1])}." if len(places) > 1 else "."))
    meta = {"source_url": MARKS, "source_urls": [MARKS, *FILES.values()],
            "latest_data": max(newest + [r["from_utc"] for r in places]),
            "latest_data_meaning": "newest recorded change at this mark", "notes": notes}
    note_skipped(meta, skipped)
    if missing:
        meta.update(partial=True, unavailable=missing)
    if args.date:
        meta["date_utc"] = args.date.isoformat()
    return [record], meta


def distance_km(lon, lat, r):
    a, b = math.radians(lat), math.radians(r["latitude"])
    half = (math.sin((b - a) / 2) ** 2
            + math.cos(a) * math.cos(b) * math.sin(math.radians(r["longitude"] - lon) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(half))


def many_marks(args):
    if args.radius and not args.near:
        raise Invalid("--radius needs --near LON,LAT")
    held, skipped = marks()
    newest = {r["mark"]: r for r in held}  # sorted by date, so the last position of each mark stays
    found = list(newest.values())
    if args.network:
        known = sorted({r["network"] for r in found})
        if args.network.upper() not in known:
            raise Invalid(f"unknown network {args.network!r}. The file has "
                          + ", ".join(f"{n} ({NETWORKS.get(n, 'name unknown')})" for n in known))
        found = [r for r in found if r["network"] == args.network.upper()]
    if args.name:
        found = [r for r in found if plain(args.name) in plain(r["name"]) or plain(args.name) == plain(r["mark"])]
    if args.open_only:
        found = [r for r in found if r["to_utc"] is None]
    if args.near:
        found = [dict(r, distance_km=round(distance_km(*args.near, r), 1)) for r in found]
        found = sorted((r for r in found if r["distance_km"] <= (args.radius or 50)), key=lambda r: r["distance_km"])
    if args.bbox:
        west, south, east, north = args.bbox
        found = [r for r in found if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    meta = {"source_url": MARKS, "latest_data": max(r["from_utc"] for r in held), "notes": [RECORD_NOTE],
            "marks_in_source": len(newest), "total": len(found), "returned": min(len(found), args.limit),
            "truncated": len(found) > args.limit}
    if meta["truncated"]:
        meta["notes"].append(f"Showing {args.limit} of {len(found)} marks. Raise --limit for the rest.")
    note_skipped(meta, skipped)
    return found[:args.limit], meta


def answer(args):
    return one_mark(args) if args.command == "mark" else many_marks(args)


def span(r):
    return f"{r['from_utc'][:16]}Z to {r['to_utc'][:16] + 'Z' if r['to_utc'] else 'open'}"


def show(args, found, meta):
    if args.command == "marks":
        for r in found:
            far = f"  {r['distance_km']} km" if "distance_km" in r else ""
            print(f"{r['mark']}  {r['name']}  {r['network']} {r['network_name'] or ''}  {r['latitude']}, {r['longitude']} "
                  f"({r['datum']})  {span(r)}{far}")
        if not found:
            print("No marks matched.")
        return
    r = found[0]
    print(f"{r['mark']}  {r['name']}  network {r['network']} {r['network_name'] or ''}")
    for p in r["positions"]:
        print(f"  position {p['latitude']}, {p['longitude']}, {p['elevation_m']} m, {p['datum']}  {span(p)}")
    for m in r["monuments"] or []:
        print(f"  monument {m['monument_type']}, {m['mark_type']}, foundation {m['foundation_type']}  {span(m)}")
    for a in r["antennas"] or []:
        print(f"  antenna {a['make']} {a['model']} serial {a['serial']}, {a['height_above_mark_m']} m above mark  {span(a)}")
    for x in r["receivers"] or []:
        print(f"  receiver {x['make']} {x['model']} serial {x['serial']}  {span(x)}")


def point(text):
    try:
        lon, lat = (float(v) for v in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--near takes LON,LAT, for example 174.78,-41.29") from exc
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise argparse.ArgumentTypeError("--near takes longitude first, then latitude, in degrees")
    return lon, lat


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("mark", help="monument, antennas and receivers at one mark")
    one.add_argument("mark", help="four-character mark code, such as AUCK")
    one.add_argument("--date", type=iso_date, help="only what was installed on this UTC date, YYYY-MM-DD")
    many = sub.add_parser("marks", help="find marks by name, network or place")
    many.add_argument("--name", help="part of the station name, or a mark code")
    many.add_argument("--network", help="network code, such as LI")
    many.add_argument("--near", type=point, metavar="LON,LAT", help="closest marks to this point first. Write --near=-176.5,-43.9 when the longitude is negative")
    many.add_argument("--radius", type=positive, metavar="KM", help="distance for --near in km (default 50)")
    many.add_argument("--open-only", action="store_true", help="leave out marks with an end date")
    many.add_argument("--limit", type=positive, default=50, help="records to return (default 50)")
    add_spatial_arguments(many)
    for command in (one, many):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, MARKS, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
