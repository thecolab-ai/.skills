#!/usr/bin/env python3
"""Read historical Australian domestic airline city pairs or industry totals from BITRE."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Bureau of Infrastructure and Transport Research Economics (BITRE)"
LICENCE = "Creative Commons Attribution 3.0 Australia"
BASE = "https://data.gov.au/data/dataset/c5029f2a-39b3-4aef-8ae1-73e7962f6170/resource/"
FILES = {
    "routes": "677d307f-6a1f-4de4-9b85-5e1aa7074423/download/dom_citypairs_web.csv",
    "national": "c8c5774c-bfbc-498b-83b6-154a6545b1ca/download/dom_totals_web.csv",
}
COLUMNS = {
    "routes": "City1,City2,Month,Passenger_Trips,Aircraft_Trips,Passenger_Load_Factor,Distance_GC_(km),RPKs,ASKs,Seats,Year,Month_num",
    "national": "Month,Passenger_Trips,RPKs,ASKs,Passenger_Load_Factor,Aircraft_Trips,Seats,Year,Month_num",
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download(series):
    url = BASE + FILES[series]
    info_url = "https://data.gov.au/data/api/3/action/resource_show?id=" + FILES[series].split("/")[0]
    response = nzfetch.fetch_json(info_url, allowed_hosts={"data.gov.au"}, timeout=10)
    if not isinstance(response, dict) or response.get("success") is not True:
        raise ValueError("Missing CKAN resource metadata")
    info = response.get("result")
    if not isinstance(info, dict) or info.get("url") != url or info.get("format") != "CSV":
        raise ValueError("BITRE resource changed")
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"data.gov.au"}, timeout=15, max_bytes=6_000_000)
    if final != url or len(body) != info.get("size"):
        raise ValueError("CSV URL or byte count differs from catalogue, possibly incomplete")
    return body.decode("utf-8-sig")


def parse(text, series, requested, today):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    if reader.fieldnames != COLUMNS[series].split(","):
        raise ValueError("Unexpected domestic traffic CSV columns")
    latest = ""
    records = {}
    for row in reader:
        if None in row or not all(v and v.strip() for v in row.values()):
            raise ValueError("Missing value or malformed CSV row")
        first = date(int(row["Year"]), int(row["Month_num"]), 1)
        if row["Month"] != f"{MONTHS[first.month - 1]}-{str(first.year)[-2:]}":
            raise ValueError("Inconsistent month in time series")
        period = first.isoformat()[:7]
        latest = max(latest, period)
        if period != requested:
            continue
        cities = [row["City1"].strip(), row["City2"].strip()] if series == "routes" else []
        identity = tuple(sorted(c.casefold() for c in cities))
        if cities and identity[0] == identity[1]:
            raise ValueError("Unexpected repeated city")
        fields = {"Passenger_Trips": "passenger_trips", "Aircraft_Trips": "aircraft_trips", "Seats": "seats",
                  "RPKs": "revenue_passenger_km", "ASKs": "available_seat_km"}
        if cities:
            fields["Distance_GC_(km)"] = "great_circle_km"
        if (any(not re.fullmatch("[0-9]{1,12}", row[key]) for key in fields)
                or not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?", row["Passenger_Load_Factor"])):
            raise ValueError("Invalid passenger, capacity, distance or load data")
        values = {output: int(row[key]) for key, output in fields.items()}
        load = float(row["Passenger_Load_Factor"])
        notes = []
        if not values["seats"] or not values["passenger_trips"] or values.get("great_circle_km") == 0:
            notes.append("Published zero. Coverage unknown. Do not infer suspended service.")
        if load > 100 or values["passenger_trips"] > values["seats"]:
            notes.append("Source reports more passengers than seats or load above 100%. Reliability unknown.")
        item = dict(month=period, passenger_load_factor_pct=load, **values)
        if cities:
            item.update(city1=cities[0], city2=cities[1])
        if identity in records:
            previous = records[identity]
            if not cities or any(previous[k] != value for k, value in item.items()):
                raise ValueError("Conflicting city-pair data or repeated national total")
            previous["source_rows"] += 1
            previous["warnings"].append("Identical city pair repeated in the CSV. Shown once.")
        else:
            records[identity] = dict(item, source_rows=1, warnings=notes)
    if not latest or latest >= today.strftime("%Y-%m"):
        raise ValueError("Missing or unfinished reporting period")
    if not records:
        raise InputError(f"No data for {requested}. File ends in {latest}")
    return latest, records


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=FILES)
    parser.add_argument("--month", required=True, metavar="YYYY-MM", help="historical reporting month")
    parser.add_argument("--city", help="exact city name on either side of a route")
    parser.add_argument("--other-city", help="second city for a single pair")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"(19|20)[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise InputError("Expected --month YYYY-MM")
    names = [c.strip().casefold() for c in (args.city, args.other_city) if c is not None]
    if (args.other_city is not None and args.city is None or names and args.series != "routes"
            or "" in names or len(set(names)) != len(names)):
        raise InputError("Use --city and optionally a different --other-city with routes only")
    text = download(args.series)
    url = BASE + FILES[args.series]
    meta = provenance(url, OWNER, licence=LICENCE)
    latest, records = parse(text, args.series, args.month, datetime.now(timezone.utc))
    rows = [r for pair, r in records.items() if all(name in pair for name in names)]
    if not rows:
        raise InputError("No matching city pair for this month. Traffic unknown.")
    note = ("Published top routes only. City pairs have no directional split."
            if args.series == "routes" else "Published domestic industry totals.")
    meta.update(latest_data=latest, series=args.series, total=len(rows), returned=len(rows), paging_complete=True,
                coverage=note, attribution=f"{OWNER}, Australia, Domestic Airlines - Top Routes and Totals, "
                                          f"sourced on {meta['retrieved_at'][:10]}, {url}")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (nzfetch.FetchError, ValueError, OverflowError, csv.Error) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        payload = error_envelope(code, message, provenance(
            "https://data.gov.au/data/dataset/domestic-airlines-top-routes-and-totals", OWNER, licence=LICENCE),
            retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['attribution']} | retrieved {meta['retrieved_at']} | file ends {meta['latest_data']}")
        print(f"{meta['total']} matches in full CSV. {meta['coverage']}")
        for r in payload["results"]:
            print(r["month"], f"{r['city1']} / {r['city2']} | {r['great_circle_km']} km" if "city1" in r else "National")
            print(f"  {r['passenger_trips']} passenger trips | {r['aircraft_trips']} aircraft trips | "
                  f"{r['seats']} seats | load {r['passenger_load_factor_pct']}%")
            print(f"  {r['revenue_passenger_km']} revenue passenger km | {r['available_seat_km']} available seat km")
            for warning in r["warnings"]:
                print(" ", warning)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
