#!/usr/bin/env python3
"""Transitional housing places, and households in Housing First, Rapid Rehousing and Sustaining Tenancies."""
from __future__ import annotations

import argparse
from typing import Any

from core import Parser, changed, envelope, fetch_file, fetch_page, now, refuse, run
from periods import choose_areas, month, months_from, number, spans, stale_warning
from xlsx import Workbook, excel_date, workbook_link

NAME = "nz-transitional-housing"
PAGE = "https://www.hud.govt.nz/stats-and-insights/the-government-housing-dashboard/further-information"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (government housing dashboard)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
LINK = r"/Housing-dashboard-data-download-[^/?]*\.xlsx(\?|$)"
COLUMNS = ("programme", "series", "category_1_name", "category_1_value", "area_type", "area_name", "reporting_month", "value")
AREA_TYPES = {"National": "national", "Region": "region", "Territorial Authority": "council"}
PROGRAMMES = {
    "housing-first": ("Housing First", {"Households Currently Housed": "households_housed", "Households Waiting to be Housed": "households_waiting"}),
    "rapid-rehousing": ("Rapid Rehousing", {"Households Currently Housed": "households_housed", "Households Waiting to be Housed": "households_waiting"}),
    "sustaining-tenancies": ("Sustaining Tenancies", {"Households Currently in Service": "households_in_service"}),
}
HIDDEN = {"S": "suppressed by the source to protect small numbers", "NA": "not available"}
PLACES_NOTE = "Contracted places were contracted and available for use at month end. They are not vacancies, properties or people housed."
REVISED_NOTE = "The latest three months of Housing First and Rapid Rehousing figures are provisional: the source revises them each month."

ZERO_NOTE = "A published 0 is not explained by the source: it can mean the programme is not run in that region, or had not started."


def read(book: Workbook, sheet: str, programme: str, series: dict[str, str], kinds: set[str], skipped: list[str]) -> dict[tuple, dict[str, Any]]:
    """{(area type, area, month): {field: value, or None}} for one programme's totals. Odd cells are named in skipped."""
    found: dict[tuple, dict[str, Any]] = {}
    seen = set()
    for row in book.table(sheet, COLUMNS):
        if row["programme"] != programme or row["series"] not in series or row["area_type"] not in AREA_TYPES:
            continue
        if AREA_TYPES[row["area_type"]] not in kinds or (row["category_1_name"], row["category_1_value"]) != ("Total", "Total"):
            continue
        seen.add(row["series"])
        field, label = series[row["series"]], f"{sheet} row {row['_row']} ({programme}, {row['area_name'] or 'no area'})"
        try:
            if not row["area_name"]:
                raise ValueError("no area name")
            key = (AREA_TYPES[row["area_type"]], row["area_name"], excel_date(row["reporting_month"])[:7])
            value = None if row["value"] in HIDDEN else number(row["value"])
            if value is not None and value < 0:
                raise ValueError(f"negative count {value}")
        except ValueError as exc:
            skipped.append(f"{label}: {exc}")
            continue
        cells = found.setdefault(key, {"why_hidden": {}})
        if field in cells and cells[field] != value:
            skipped.append(f"{label}: a second, different figure for {key[2]}")
            continue
        cells[field] = value
        if value is None:
            cells["why_hidden"][field] = HIDDEN[row["value"]]
    if seen != set(series):
        raise changed(f"sheet '{sheet}' has no '{programme}' rows for {', '.join(sorted(set(series) - seen))}", book.url)
    if not any(value is not None for cells in found.values() for value in cells.values() if not isinstance(value, dict)):
        raise changed(f"sheet '{sheet}' has no readable '{programme}' figures", book.url)
    return found


def pick(table: dict[tuple, dict], args: argparse.Namespace, what: str, warnings: list[str]) -> tuple[list[tuple], str]:
    """Keys asked for, in order, and the newest month of the series."""
    latest = max(key[2] for key in table)
    start, end = (month(value, option) if value else None for value, option in ((args.since, "--from"), (args.to, "--to")))
    if (start or end) and not args.area:
        raise refuse("--from and --to need --area, so that the answer stays readable.")
    first = min(key[2] for key in table)
    if (start and end and start > end) or (start and start > latest) or (end and end < first):
        raise refuse(f"no figures for that period: {what} run from {first} to {latest}.")
    if args.area:
        areas = set(choose_areas(args.area, {key[1] for key in table}, f"area in the {what}", warnings))
        if len(areas) > 1:
            warnings.append(f"'{args.area}' matches {len(areas)} areas: {', '.join(sorted(areas))}. Name the one you use.")
    else:
        areas = {key[1] for key in table}
    if not (start or end):
        keys = [key for key in table if key[1] in areas and key[2] == latest]
        absent = sorted(areas - {key[1] for key in keys})
        if absent:
            warnings.append(f"INCOMPLETE: no row for {latest} for {', '.join(absent)}.")
    else:
        keys = [key for key in table if key[1] in areas and (start or first) <= key[2] <= (end or latest)]
        wanted = months_from(start or first, min(end or latest, latest))
        for area in sorted(areas):
            missing = [one for one in wanted if one not in {key[2] for key in keys if key[1] == area}]
            if missing:
                warnings.append(f"INCOMPLETE: no {area} row for {len(missing)} of the {len(wanted)} months asked for: {spans(missing)}.")
        if end and end > latest:
            warnings.append(f"The newest month is {latest}, so nothing later is included.")
    order = {"national": 0, "region": 1, "council": 2}
    return sorted(keys, key=lambda key: (order[key[0]], key[1], key[2])), latest


def handle(args: argparse.Namespace) -> dict[str, Any]:
    page = fetch_page(PAGE)
    url = workbook_link(page, PAGE, LINK)
    book = Workbook(fetch_file(url), url)
    retrieved = now()
    skipped: list[str] = []
    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    latest = ""
    if args.command in ("places", "areas"):
        contracted = {"Contracted Places": "contracted_places"}
        kinds = {args.area_type} if args.command == "places" and args.area_type else set(AREA_TYPES.values())
        table: dict[tuple, dict] = {}
        if kinds & {"national", "region"}:
            # The council sheet repeats the regions but hides some of them, so regions come from their own sheet.
            table.update(read(book, "Transitional housing", "Transitional Housing", contracted, kinds & {"national", "region"}, skipped))
        if "council" in kinds and (args.command == "areas" or args.area or args.area_type):
            table.update(read(book, "Key stats by TA", "Transitional Housing", contracted, {"council"}, skipped))
    if args.command == "places":
        keys, latest = pick(table, args, "transitional housing figures", warnings)
        for key in keys:
            row = {"area": key[1], "area_type": key[0], "month": key[2], "contracted_places": table[key].get("contracted_places")}
            if table[key]["why_hidden"]:
                row["note"] = table[key]["why_hidden"]["contracted_places"]
            results.append(row)
        warnings.append(PLACES_NOTE)
    elif args.command == "areas":
        latest = max(key[2] for key in table)
        programme, series = PROGRAMMES["housing-first"]
        supported = {key[1] for key in read(book, "Supported housing", programme, series, {"national", "region"}, skipped)}
        for kind, area in sorted({key[:2] for key in table}, key=lambda pair: (list(AREA_TYPES.values()).index(pair[0]), pair[1])):
            months = [key[2] for key in table if key[:2] == (kind, area)]
            results.append({"area": area, "area_type": kind, "places_from": min(months), "places_to": max(months), "households_command": area in supported and kind != "council"})
    else:
        for choice in [args.programme] if args.programme else list(PROGRAMMES):
            programme, series = PROGRAMMES[choice]
            table = read(book, "Supported housing", programme, series, {"national", "region"}, skipped)
            notes: list[str] = []
            keys, newest = pick(table, args, f"{programme} figures (national and regional only, not councils)", notes)
            latest = max(latest, newest)
            warnings += [note for note in notes if note not in warnings]
            provisional = months_from("2000-01", newest)[-3:] if choice != "sustaining-tenancies" else []
            for key in keys:
                row = {"programme": programme, "area": key[1], "area_type": key[0], "month": key[2]}
                row.update({field: table[key].get(field) for field in series.values()})
                row["provisional"] = key[2] in provisional
                hidden = [f"{field}: {why}" for field, why in table[key]["why_hidden"].items()]
                hidden += [f"{field}: no row in the source" for field in series.values() if field not in table[key]]
                if hidden:
                    row["note"] = "; ".join(hidden)
                results.append(row)
        if any(row["provisional"] for row in results):
            warnings.append(REVISED_NOTE)
        if any(value == 0 for row in results for key, value in row.items() if key.startswith("households")):
            warnings.append(ZERO_NOTE)
        warnings.append("Waiting households are waiting for that programme. They are not the state house waiting list (Housing Register).")
    warnings = stale_warning(latest, 3, "figures") + warnings
    return envelope(results, url=url, publisher=PUBLISHER, licence=LICENCE, retrieved_at=retrieved, latest=latest, warnings=warnings,
                    skipped=skipped, latest_data_meaning="newest month in the series", source_page=PAGE)


def shown(value: Any) -> str:
    return "not published" if value is None else f"{value:,}"


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    for row in payload["results"]:
        if args.command == "places":
            print(f"{row['area']} ({row['area_type']}), {row['month']}: contracted places {shown(row['contracted_places'])}{' - ' + row['note'] if 'note' in row else ''}")
        elif args.command == "areas":
            print(f"{row['area']} ({row['area_type']}), places {row['places_from']} to {row['places_to']}")
        else:
            figures = [f"{shown(row[field])} {label}" for field, label in (
                ("households_housed", "housed"), ("households_waiting", "waiting"), ("households_in_service", "in service")) if field in row]
            print(f"{row['programme']}, {row['area']} ({row['area_type']}), {row['month']}: households {', '.join(figures)}{' (provisional)' if row['provisional'] else ''}")


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    places = sub.add_parser("places", help="contracted transitional housing places")
    places.add_argument("--area-type", choices=tuple(AREA_TYPES.values()), help="only this kind of area; 'council' without --area lists every council")
    households = sub.add_parser("households", help="households housed by, waiting for or in the support programmes")
    households.add_argument("--programme", choices=tuple(PROGRAMMES), help="one programme; all three if left out")
    for command in (places, households):
        command.add_argument("--area", help="New Zealand, a region or (for places) a council, such as 'Hamilton City'")
        command.add_argument("--from", dest="since", metavar="YYYY-MM", help="first month; needs --area")
        command.add_argument("--to", metavar="YYYY-MM", help="last month; needs --area")
    areas = sub.add_parser("areas", help="area names and the months they cover")
    for command in (places, households, areas):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=PAGE, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
