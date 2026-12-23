#!/usr/bin/env python3
"""Read monthly public transport performance by line in Victoria."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "opendata.transport.vic.gov.au"
DATASET = "public-transport-operational-performance"
URL = f"https://{HOST}/api/3/action/package_show?id={DATASET}"
BASE = f"https://{HOST}/dataset/ad5c3923-db19-4f53-b78d-5a2df040ca07/resource/"
OWNER = "Victorian Department of Transport and Planning"
ZONE = "Australia/Melbourne"
MONTHS = "January February March April May June July August September October November December".split()
FILES = {
    "train": ("8a216778-f1e1-414f-885e-7c2a02ab9704", "metro_train_operational_performance"),
    "vline": ("87da870b-fe46-4f87-a229-370d91b3a8de", "regional_train_operational_performance"),
    "tram": ("422c8abe-ee73-4c7d-b573-f9f6460cb406", "metro_tram_operational_performance_mr5"),
    "bus": ("5456e673-0c85-4a6b-a951-5869a9ba4558", "metro_bus_operational_performance"),
}
# Preserve DTP's metric labels, units and spelling. Bus monitoring differs from train counts.
HEADERS = {
    "train": (
        "Year,Month,Line,% timetable delivered (Train),% ontime (Train|dest),% cancelled (Train),% short "
        "(Train),% bypass (Train),% skip services (Train),# scheduled (Train),# scheduled (Train|dest),# "
        "ontime (Train|dest),# cancelled (Train),# short (Train),# bypass (Train|Loops),# skip services "
        "(Train)"
    ),
    "vline": (
        "Year,Month,Line,% timetable delivered (V/Line),% ontime (V/Line|dest),% cancelled (V/Line),# "
        "scheduled (V/Line),# scheduled (V/Line|dest),# ontime (V/Line|dest),# cancelled (V/Line)"
    ),
    "tram": (
        "Year,Month,Line,% public punctuality (MR5),% public reliability (MR5),# punctuality monitoring "
        "point (delivered|Ontime),# punctuality monitoring points (delivered),# reliability monitoring "
        "points (delivered),# reliability monitoring points (scheduled)"
    ),
    "bus": (
        "Year,Month,Operator Name,Line,% allocated,% journeys monitored (Bus),% ontime (ArrDep|tp),# "
        "services unique,# journeys moniored,# ontime (ArrDep|tp),# not ontime (ArrDep|tp),# punctuality "
        "events (ArrDep|tp),# loaded,# allocated"
    ),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download(mode, meta):
    resource, stem = FILES[mode]
    url = f"{BASE}{resource}/download/{stem}_by_month_and_line.csv"
    catalogue = nzfetch.fetch_json(URL, timeout=15, max_bytes=500_000, allowed_hosts={HOST})
    if catalogue["success"] is not True or catalogue["result"]["name"] != DATASET:
        raise ValueError("Unexpected catalogue response")
    entry, = [r for r in catalogue["result"]["resources"] if r["id"] == resource]
    if entry["url"] != url or entry["format"] != "CSV" or type(entry["size"]) is not int:
        raise ValueError("Unexpected DTP resource metadata")
    meta.update(source_url=url, catalogue_url=URL)
    raw, _, _ = nzfetch.fetch_bytes(url, timeout=20, max_bytes=6_000_000, allowed_hosts={HOST})
    if len(raw) != entry["size"] or not raw.endswith(b"\n"):
        raise ValueError("Incomplete CSV or catalogue size mismatch")
    return raw.decode("utf-8-sig")


def metric(label, value):
    if value in ("", "null"):
        return None
    if label.startswith("%") and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) and float(value) <= 100:
        return float(value)
    if label.startswith("#") and re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        return int(value.replace(",", ""))
    raise ValueError(f"Unexpected value for {label}")


def select(text, args, today, meta):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    if header != HEADERS[args.mode].split(","):
        raise ValueError("Changed line performance headers")
    position = header.index("Line")
    seen = set()
    periods = set()
    latest = 0
    selected = []
    for row in reader:
        if len(row) != len(header) or not re.fullmatch("[0-9]{4}", row[0]):
            raise ValueError("Malformed row or year")
        year, month = int(row[0]), MONTHS.index(row[1]) + 1
        period = year * 12 + month
        periods.add(period)
        line = row[position].strip()
        operator = row[2].strip() if args.mode == "bus" else None
        key = (period, line.casefold(), operator)
        if not line or operator == "" or key in seen:
            raise ValueError("Missing or duplicate line and operator")
        seen.add(key)
        if period > latest:
            latest = period
            if not args.month:
                selected.clear()
        date = f"{year:04d}-{month:02d}"
        if (args.month and date != args.month) or (not args.month and period != latest):
            continue
        values = {k: metric(k, v) for k, v in zip(header[position+1:], row[position+1:])}
        if all(v is None for v in values.values()):
            raise ValueError("No readable performance metrics")
        selected.append(dict(month=date, line=line, operator=operator, metrics=values,
                             unknown=[k for k, v in values.items() if v is None]))
    if not periods or latest - min(periods) + 1 != len(periods):
        raise ValueError("Empty history or missing reporting month")
    age = today.year * 12 + today.month - latest
    if age < 1:
        raise ValueError("Latest month incomplete or in the future")
    year, offset = divmod(latest - 1, 12)
    last = f"{year:04d}-{offset+1:02d}"
    warnings = [f"Possibly stale. Last published month {last}."] if age > 2 else []
    if not selected:
        raise InputError(f"Month unavailable. Latest published for {args.mode} is {last}")
    found = [r for r in selected if not args.line or r["line"].casefold() == args.line.strip().casefold()]
    if not found:
        raise InputError("No matching line this month. Omit --line to list published lines")
    meta.update(latest_data=last, timezone=ZONE, mode=args.mode, month=found[0]["month"],
                total=len(selected), returned=len(found), paging_complete=True, warnings=warnings,
                units="% = percent, # = count of the named services, journeys, events or monitoring points")
    return result_envelope(found, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=FILES)
    parser.add_argument("--line", help="exact line name or route number")
    parser.add_argument("--month", help="YYYY-MM, default latest for mode")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.line is not None and not args.line.strip():
            raise InputError("Supply a line or omit --line")
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM")
        text = download(args.mode, meta)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        return select(text, args, datetime.now(ZoneInfo(ZONE)).date(), meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify DTP performance data: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['mode']} {meta['month']} | {meta['returned']} of {meta['total']} rows")
        print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")
        for note in meta["warnings"]:
            print(note)
        for row in data["results"]:
            print(row["line"], row["operator"] or "")
            for name, value in row["metrics"].items():
                print(f"  {name} = {value if value is not None else 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
