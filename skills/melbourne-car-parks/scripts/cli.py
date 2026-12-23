#!/usr/bin/env python3
"""Look up City of Melbourne CLUE off-street parking capacity by census year."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
DATASET = "off-street-car-parks-with-capacity-and-type"
SOURCE = f"https://{HOST}/explore/dataset/{DATASET}/"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}/records"
GROUP = "census_year,clue_small_area,parking_type"
ZONE = "Australia/Melbourne"
PAGE = 100


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def term(value):
    if not value.strip():
        raise InputError("Supply a non-empty search term")
    return value.strip().casefold()


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("areas", "sites"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument("year", type=int)
        cmd.add_argument("--area", type=term, help="exact CLUE small area")
        cmd.add_argument("--json", action="store_true")
        if name == "sites":
            cmd.add_argument("--address", type=term, help="part of published building address")
            cmd.add_argument("--limit", type=int, default=20)
            add_spatial_arguments(cmd)
    args = parser.parse_args(argv)
    if not 2002 <= args.year <= datetime.now(ZoneInfo(ZONE)).year:
        raise InputError("Choose a census year from 2002 through the current year")
    if args.command == "sites" and not 1 <= args.limit <= 500:
        raise InputError("Choose a limit from 1 to 500")
    return args


def request(meta, **params):
    url = API + "?" + urlencode(dict(params, limit=PAGE))
    meta["queries"].append(url)
    page = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    n, rows = page["total_count"], page["results"]
    offset = params.get("offset", 0)
    if (type(n) is not int or n < 0 or not isinstance(rows, list)
            or len(rows) != min(n - offset, PAGE) or not all(isinstance(r, dict) for r in rows)):
        raise ValueError("Invalid or truncated census page")
    return n, rows


def groups(year, where, meta):
    n, rows = request(meta, where=where, group_by=GROUP,
                      select=GROUP + ",count(*) as records,sum(parking_spaces) as total,count(parking_spaces) as known")
    if not rows:
        raise InputError("No CLUE data returned for that census year")
    result = {}
    for row in rows:
        area, kind = row["clue_small_area"], row["parking_type"]
        if (row["census_year"] != f"{year}-01-01T00:00:00+00:00" or not area.strip()
                or kind not in ("Commercial", "Private", "Residential")
                or any(type(row[k]) is not int or row[k] < 1 for k in ("records", "total", "known"))
                or row["records"] != row["known"] or (area, kind) in result):
            raise ValueError("Invalid or incomplete parking totals")
        result[area, kind] = dict(clue_small_area=area, parking_type=kind,
                                  property_records=row["records"], parking_spaces=row["total"])
    if n != len(result):
        raise ValueError("Incomplete census groups")
    return [result[k] for k in sorted(result)]


def commercial(year, where, totals, meta):
    expected = {r["clue_small_area"]: [r["property_records"], r["parking_spaces"]]
                for r in totals if r["parking_type"] == "Commercial"}
    count = sum(x[0] for x in expected.values())
    if not 0 < count <= 500:
        raise ValueError("Missing or unexpectedly large commercial census")
    sites = {}
    for offset in range(0, count, PAGE):
        n, rows = request(meta, where=where + " and parking_type='Commercial'",
                          order_by="property_id,base_property_id,building_address", offset=offset)
        if n != count:
            raise ValueError("Commercial row count changed")
        for r in rows:
            key, spaces, point = r["property_id"], r["parking_spaces"], r["location"]
            if (r["census_year"] != str(year) or r["parking_type"] != "Commercial" or not key.strip()
                    or key in sites or not r["building_address"].strip() or type(spaces) is not int or spaces < 1):
                raise ValueError("Invalid or repeated commercial record")
            if point is not None and not (144 < point["lon"] < 146 and -39 < point["lat"] < -37):
                raise ValueError("Unexpected location")
            balance = expected[r["clue_small_area"]]
            balance[0] -= 1
            balance[1] -= spaces
            sites[key] = {k: r[k] for k in ("property_id", "building_address", "parking_spaces",
                                           "parking_type", "clue_small_area", "location")}
    if any(v != [0, 0] for v in expected.values()):
        raise ValueError("Commercial rows do not reconcile with the area's totals")
    return sorted(sites.values(), key=lambda r: (-r["parking_spaces"], r["property_id"]))


def feature(row):
    p = row["location"]
    geometry = None if p is None else dict(type="Point", coordinates=[p["lon"], p["lat"]])
    return dict(type="Feature", geometry=geometry, properties={k: v for k, v in row.items() if k != "location"})


def read(argv):
    meta = provenance(SOURCE, "City of Melbourne", licence="CC BY 4.0")
    meta.update(queries=[], time_zone=ZONE, units="off-street spaces",
                note="Annual census capacity only. Current operation and vacancies unknown. Absent categories are unknown.")
    try:
        args = query(argv)
        where = f"census_year=date'{args.year}-01-01'"
        totals = groups(args.year, where, meta)
        meta.update(latest_data=str(args.year), census_year=args.year, area_groups=len(totals))
        rows = totals if args.command == "areas" else commercial(args.year, where, totals, meta)
        meta.update(source_rows=len(rows), paging_complete=True)
        if args.area:
            rows = [r for r in rows if r["clue_small_area"].casefold() == args.area]
        unknown = 0
        if args.command == "sites":
            if args.address:
                rows = [r for r in rows if args.address in r["building_address"].casefold()]
            if args.bbox:
                w, s, e, n = args.bbox
                unknown = sum(r["location"] is None for r in rows)
                rows = [r for r in rows if (p := r["location"]) and w <= p["lon"] <= e and s <= p["lat"] <= n]
        shown = rows[:args.limit] if args.command == "sites" else rows
        meta.update(total=len(rows), returned=len(shown), unlocated_excluded=unknown,
                    partial=bool(unknown or len(shown) < len(rows)))
        if not rows:
            raise InputError(f"No confirmed matches for these filters. Locations unknown for {unknown} excluded records.")
        if args.command == "sites" and args.format == "geojson":
            return geojson_envelope([feature(r) for r in shown], meta)
        return result_envelope(shown, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Melbourne census data: {exc}", meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Melbourne CLUE {m['census_year']} | {ZONE} | CC BY 4.0 | {SOURCE} | retrieved {m['retrieved_at']}")
        print(m["note"])
        print(f"{m['returned']} of {m['total']} matches | excluded without location {m['unlocated_excluded']}",
              "(partial)" if m["partial"] else "")
        for r in data["results"]:
            print(f"{r['clue_small_area']} | {r['parking_type']} | {r['parking_spaces']} spaces",
                  r.get("building_address", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
