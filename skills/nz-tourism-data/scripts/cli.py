#!/usr/bin/env python3
"""Look up guest nights, occupancy and guest arrivals in New Zealand commercial accommodation by area and month."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PAGE = "https://teic.mbie.govt.nz/teiccategories/datareleases/adp/"
FILE = "https://teic.mbie.govt.nz/assets/adp/ADP_All_Measures.csv"
HOSTS = {"teic.mbie.govt.nz"}
PUBLISHER = "Ministry of Business, Innovation and Employment (Accommodation Data Programme, run by Fresh Information Ltd)"
LICENCE = "CC BY 4.0"
COLUMNS = ["Month", "Area type", "Area", "Property", "Measure", "Value", "Flag"]
AREA_TYPES = {"RTO": "tourism region", "TA": "council district", "RC": "regional council"}
PROPERTIES = {"total": "Total", "hotels": "Hotels", "motels-large": "Motels & apartments (>20)", "motels-small": "Motels & apartments (6-20)",
              "backpackers": "Backpackers", "holiday-parks": "Holiday parks & campgrounds", "lodges": "Lodges & boutique accommodation"}
MEASURES = {  # source measure: (output field, is a share to show as a percentage)
    "Occupancy rate": ("occupancy_rate_percent", True), "Capacity utilisation rate": ("capacity_utilisation_percent", True),
    "Total guest nights": ("guest_nights", False), "Domestic guest nights": ("domestic_guest_nights", False),
    "International guest nights": ("international_guest_nights", False), "Guest arrivals": ("guest_arrivals", False),
    "Average nights stayed per guest": ("average_nights_per_guest", False), "Stay unit nights occupied": ("stay_unit_nights_occupied", False),
    "Number of establishments": ("establishments", False), "Number of active establishments": ("active_establishments", False),
    "Number of stay units": ("stay_units", False),
}
QUALITY = "Quality indicator"
NOTE = ("Survey estimates for commercial places with six or more units. Holiday homes, small hosts and most emergency housing are not "
        "included. 'withheld' means confidential and 'no data' means none was available; neither is zero.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def month(value: str) -> str:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a month like 2026-10")
    return value


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    command = commands.add_parser("accommodation", help="occupancy, guest nights and arrivals for an area")
    command.add_argument("area", nargs="?", default="New Zealand", help='area name, e.g. Queenstown (default "New Zealand")')
    command.add_argument("--property", choices=PROPERTIES, default="total", help="kind of accommodation (tourism regions only)")
    command.add_argument("--from", dest="start", type=month, help="first month, YYYY-MM (default: the last 13 months)")
    command.add_argument("--to", dest="end", type=month, help="last month, YYYY-MM")
    command.add_argument("--json", action="store_true")
    commands.add_parser("areas", help="area names in the data").add_argument("--json", action="store_true")
    return root


def plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("'", "").replace("’", "")))


def parse(body: bytes) -> dict:
    """{(month, area type, area, property): {measure: (value, flag)}} for the whole file."""
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig")))
    header = next(reader, [])
    if header != COLUMNS:
        raise ValueError(f"the accommodation file's columns changed: {header[:10]}")
    data: dict = {}
    months: dict[str, str] = {}
    for row in reader:
        if len(row) != len(COLUMNS):
            raise ValueError(f"the accommodation file has a broken row, so it may be cut short: {row}")
        when, kind, area, place, measure, value, flag = row
        if when not in months:
            months[when] = datetime.strptime(when, "%d/%m/%Y").strftime("%Y-%m")
        if kind not in AREA_TYPES or flag not in {"", "c", "na"}:
            raise ValueError(f"the accommodation file has an unknown area type or flag: {kind!r}, {flag!r}")
        cell = data.setdefault((months[when], kind, area, place), {})
        if measure in cell:
            raise ValueError(f"the accommodation file repeats a value: {row}")
        cell[measure] = (value, flag)
    if not data:
        raise ValueError("the accommodation file has no rows")
    # The national total closes each month; without it the newest month is incomplete.
    newest = max(key[0] for key in data)
    if QUALITY not in data.get((newest, "RC", "Total New Zealand", "Total"), {}):
        raise ValueError(f"the newest month, {newest}, has no national total; the file may be cut short")
    return data


def reading(value: str, flag: str, share: bool):
    if flag == "c" or value in {"Confidentialised", "Suppressed"}:
        return "withheld"
    if flag == "na" or value in {"No Data Available", "N/A"}:
        return "no data"
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"unexpected accommodation value: {value!r}") from None
    if share:
        return round(number * 100, 1)
    return int(number) if number.is_integer() else number


def label(kind: str, area: str) -> str:
    return "country" if area == "Total New Zealand" else AREA_TYPES[kind]


def record(key: tuple, cell: dict) -> dict:
    missing = [m for m in (*MEASURES, QUALITY) if m not in cell]
    if missing:
        raise ValueError(f"the accommodation file no longer has: {', '.join(missing)}")
    when, kind, area, place = key
    return {"month": when, "area": area, "area_type": label(kind, area), "property": place,
            **{field: reading(*cell[measure], share) for measure, (field, share) in MEASURES.items()},
            "data_quality": cell[QUALITY][0]}


def find_areas(data: dict, query: str) -> list[tuple[str, str]]:
    """Exact names first; otherwise every area whose name holds all the words."""
    wanted = plain(query)
    areas = sorted({(key[1], key[2]) for key in data})
    if wanted in {"new zealand", "nz", "total new zealand", "national"}:
        return [("RTO", "Total New Zealand")]
    areas = [a for a in areas if a[1] != "Total New Zealand"]
    bare = [a for a in areas if wanted and re.sub(r" (rto|region|district|city)$", "", plain(a[1])) == wanted]
    return bare or [a for a in areas if plain(a[1]) == wanted] or [
        a for a in areas if wanted and all(word in plain(a[1]).split() for word in wanted.split())]


def load() -> tuple[dict, dict]:
    page = nzfetch.fetch_text(PAGE, timeout=20, allowed_hosts=HOSTS)
    if FILE.rsplit("/", 1)[-1] not in page:
        raise ValueError("the accommodation page no longer links ADP_All_Measures.csv")
    warning = re.search(r"MBIE is pausing[^<]*|(?:will not publish|discontinued)[^<]*", page)
    body, _, _ = nzfetch.fetch_bytes(FILE, timeout=120, allowed_hosts=HOSTS)
    data = parse(body)
    newest = max(key[0] for key in data)
    meta = {**provenance(FILE, PUBLISHER, licence=LICENCE, latest_data=newest), "source_page": PAGE, "note": NOTE}
    now = datetime.now(timezone.utc)
    age = now.year * 12 + now.month - int(newest[:4]) * 12 - int(newest[5:])
    warnings = []
    if age > 3:
        warnings.append(f"STALE: the newest month is {newest}, {age} months ago.")
    if warning:
        warnings.append("The source page says: " + " ".join(warning[0].split()))
    if warnings:
        meta["warnings"] = warnings
    return data, meta


def accommodation(args) -> tuple[list[dict], dict]:
    if args.start and args.end and args.start > args.end:
        raise InputError("--from must not be after --to")
    data, meta = load()
    months = sorted({key[0] for key in data})
    areas = find_areas(data, args.area)
    if not areas:
        raise InputError(f"no area matches {args.area!r}; run the areas command for the names")
    if len(areas) > 12:
        raise InputError(f"{args.area!r} matches {len(areas)} areas; give more of the name")
    if args.start and args.start > months[-1] or args.end and args.end < months[0]:
        raise InputError(f"no data for those months; the file covers {months[0]} to {months[-1]}")
    chosen = [m for m in months if (args.start or months[0]) <= m <= (args.end or months[-1])]
    if not args.start:
        chosen = chosen[-13:]
    place = PROPERTIES[args.property]
    if place != "Total" and not any(kind == "RTO" for kind, _ in areas):
        raise InputError("--property is published for tourism regions only; try the tourism region instead")
    keys = [(m, kind, area, place) for kind, area in areas for m in chosen if place == "Total" or kind == "RTO"]
    rows = [record(key, data[key]) for key in keys if key in data]
    if len(rows) != len(keys):
        raise ValueError("some months are missing for this area; the file may be incomplete")
    meta.update(first_month=months[0], returned=len(rows), months=f"{chosen[0]} to {chosen[-1]}")
    if args.start and args.start < months[0]:
        meta.setdefault("warnings", []).append(f"The first month published is {months[0]}; earlier months asked for are not in this file.")
    if args.end and args.end > months[-1]:
        meta.setdefault("warnings", []).append(f"The newest month published is {months[-1]}.")
    return rows, meta


def list_areas(args) -> tuple[list[dict], dict]:
    data, meta = load()
    rows = [{"area": area, "area_type": label(kind, area)} for kind, area in sorted({(k[1], k[2]) for k in data})
            if area != "Total New Zealand" or kind == "RTO"]
    meta.update(returned=len(rows), properties=PROPERTIES)
    return rows, meta


def show(rows: list[dict], meta: dict) -> None:
    for row in rows:
        if "month" not in row:
            print(f"{row['area']} ({row['area_type']})")
            continue
        print(f"{row['month']}  {row['area']} ({row['area_type']}), {row['property']}")
        for key, value in list(row.items())[4:]:
            print(f"  {key.replace('_', ' ')}: {value if isinstance(value, str) else format(value, ',')}")
    for line in meta.get("warnings", []):
        print(line)
    print(f"\n{meta['note']}\nSource: {PUBLISHER}, {PAGE}; data to {meta['latest_data']}; retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        rows, meta = (accommodation if args.command == "accommodation" else list_areas)(args)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(rows, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(FILE, PUBLISHER, licence=LICENCE), retry_after=retry_after),
                         indent=2, ensure_ascii=False))
    else:
        print(f"nz-tourism-data: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
