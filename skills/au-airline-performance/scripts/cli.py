#!/usr/bin/env python3
"""Read monthly Australian domestic airline performance from BITRE's CSV."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

RESOURCE = "cf663ed1-0c5e-497f-aea9-e74bfda9cf44"
INFO = "https://data.gov.au/data/api/3/action/resource_show?id=" + RESOURCE
CSV = ("https://data.gov.au/data/dataset/29128ebd-dbaa-4ff5-8b86-d9f30de56452/"
       f"resource/{RESOURCE}/download/otp_time_series_web.csv")
PUBLISHER = "Bureau of Infrastructure and Transport Research Economics (BITRE)"
LICENCE = "Creative Commons Attribution 3.0 Australia"
HEADER = ("Route,Departing_Port,Arriving_Port,Airline,Month,Sectors_Scheduled,Sectors_Flown,"
          "Cancellations,Departures_On_Time,Arrivals_On_Time,Departures_Delayed,Arrivals_Delayed,"
          "Year,Month_Num").split(",")
FIELDS = [name.lower() for name in HEADER[5:12]]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NETWORK = "All Ports-All Ports"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download():
    response = nzfetch.fetch_json(INFO, timeout=10)
    if not isinstance(response, dict) or response.get("success") is not True:
        raise ValueError("Missing CKAN resource metadata")
    info = response.get("result")
    if not isinstance(info, dict) or info.get("url") != CSV or info.get("format") != "CSV":
        raise ValueError("BITRE resource changed")
    body, _, final = nzfetch.fetch_bytes(CSV, timeout=15, max_bytes=20_000_000)
    if final != CSV or len(body) != info.get("size"):
        raise ValueError("CSV URL or byte count differs from catalogue, possibly incomplete")
    return body.decode("utf-8-sig")


def parse(text, requested, today):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected BITRE CSV columns")
    latest = ""
    records = {}
    for row in reader:
        if not any(row):
            continue  # Export contains empty trailing spreadsheet rows.
        if (len(row) != len(HEADER) or not all(row[:5]) or row[0] != f"{row[1]}-{row[2]}"
                or not re.fullmatch(r"20[0-9]{2}", row[12]) or not row[13].isascii()
                or not row[13].isdigit() or not 1 <= int(row[13]) <= 12):
            raise ValueError(f"Malformed BITRE row {reader.line_num}")
        route, origin, destination, airline, label = row[:5]
        number = int(row[13])
        if label != f"{MONTHS[number - 1]}-{row[12][-2:]}":
            raise ValueError(f"Inconsistent reporting month on row {reader.line_num}")
        period = f"{row[12]}-{number:02d}"
        if period > latest:
            latest = period
            if not requested:
                records.clear()
        if period != (requested or latest):
            continue
        key = (route.casefold(), airline.casefold())
        if key in records or not all(re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?)?", v) for v in row[5:12]):
            raise ValueError(f"Duplicate or malformed counts on row {reader.line_num}")
        counts = [float(v) if "." in v else int(v) if v else None for v in row[5:12]]
        scheduled, flown, cancelled, dep, arr, dep_late, arr_late = counts
        warnings = []
        if None in counts:
            warnings.append("Blank counts are unknown")
        if any(isinstance(v, float) for v in counts):
            warnings.append("Source reports fractional counts")
        for total, a, b in ((scheduled, flown, cancelled), (flown, dep, dep_late), (flown, arr, arr_late)):
            if None not in (total, a, b) and abs(total - a - b) > 0.00001:
                warnings.append("Published counts do not reconcile")
                break
        records[key] = dict(month=period, route=route, departing_port=origin, arriving_port=destination,
                            airline=airline, **dict(zip(FIELDS, counts)), warnings=warnings)
    if not latest or latest >= today.strftime("%Y-%m"):
        raise ValueError("Missing or unfinished reporting month")
    if not records:
        raise InputError(f"No data for {requested}. Latest published month is {latest}")
    if (NETWORK.casefold(), "all airlines") not in records:
        raise ValueError("Missing industry total for reporting month")
    age = (today.year - int(latest[:4])) * 12 + today.month - int(latest[-2:])
    if age > 3 and not requested:
        raise ValueError(f"Stale time series ends in {latest}. Specify a historical --month")
    return latest, records.values()


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", metavar="YYYY-MM", help="default is latest published month")
    parser.add_argument("--route", default=NETWORK, help="directional route such as Sydney-Melbourne (default network)")
    parser.add_argument("--airline", help="exact carrier name, or All Airlines for the aggregate")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)
    if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise InputError("Expected --month YYYY-MM")
    text = download()
    meta = provenance(CSV, PUBLISHER, licence=LICENCE)
    meta["attribution"] = (f"{PUBLISHER}, Australia, Domestic Airlines - On Time Performance, "
                           f"sourced on {meta['retrieved_at'][:10]}, {CSV}")
    latest, rows = parse(text, args.month, datetime.now(timezone.utc))
    selected = [r for r in rows if r["route"].casefold() == args.route.strip().casefold()
                and (args.airline is None or r["airline"].casefold() == args.airline.strip().casefold())]
    if not selected:
        raise InputError(f"No matching route and airline reported for {args.month or latest}")
    meta.update(latest_data=latest, total=len(selected), complete=True, units="flight sectors",
                coverage="Reported rows only. All Airlines overlaps individual airlines.")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (nzfetch.FetchError, ValueError, csv.Error) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        payload = error_envelope(code, message, provenance(CSV, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['attribution']} | retrieved {meta['retrieved_at']} | latest {meta['latest_data']}")
        print(f"{meta['total']} matching rows (complete CSV), flight sectors. {meta['coverage']}")
        for row in payload["results"]:
            print(row["month"], row["route"], row["airline"])
            print("  " + ", ".join(f"{key.replace('_', ' ')} {row[key] if row[key] is not None else 'unknown'}"
                                    for key in FIELDS))
            for warning in row["warnings"]:
                print("  Warning:", warning)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
