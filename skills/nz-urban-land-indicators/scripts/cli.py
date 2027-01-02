#!/usr/bin/env python3
"""New-build sale prices and construction costs per square metre, price-cost ratios, and rural-urban land price differences."""
from __future__ import annotations

import argparse
import re
from datetime import datetime
from typing import Any

from core import Parser, changed, envelope, fetch_file, fetch_page, fold, now, refuse, run
from periods import choose_areas, number, stale_warning, today
from xlsx import Workbook, excel_date, workbook_link

NAME = "nz-urban-land-indicators"
PAGE = "https://www.hud.govt.nz/stats-and-insights/urban-land-dashboard/data-download"
LINK = r"/Urban-land-dashboard-data-download-[^/?]*\.xlsx(\?|$)"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (housing website, hud.govt.nz)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
SHEET = "Urban land efficiency indicator"
COLUMNS = ("indicator_name", "typology", "urban_area", "territorial_authority", "period", "indicator_value", "value_type", "rud_issue")
TYPES = {"houses": "Houses", "units": "Units", "apartments": "Apartments", "total": "Total residential"}
NEW_BUILDS = {
    "Price per square metre": ("sale_price_per_m2", "Monetary"),
    "Cost per square metre": ("construction_cost_per_m2", "Monetary"),
    "Price-Cost Ratio": ("price_cost_ratio", "Ratio"),
}
RURAL_URBAN = {
    "Rural-Urban Differential": ("rural_urban_ratio", "Ratio"),
    "Rural-Urban Differential value": ("rural_urban_difference_per_m2", "Monetary"),
}
FLAGS = {
    "irregular period": "Irregular period: these valuations were not made three years after the previous ones",
    "incomplete data": "Incomplete data: more than half of the data is from earlier valuation rounds",
}
HUTT = {"lower hutt", "lower hutt city", "hutt"}

Key = tuple[str, str, str]  # council, dwelling type, date


def read(book: Workbook, series: dict[str, tuple[str, str]], skipped: list[str]) -> dict[Key, dict[str, Any]]:
    table: dict[Key, dict[str, Any]] = {}
    seen = set()
    for row in book.table(SHEET, COLUMNS):
        name = row["indicator_name"]
        if name not in series:
            continue
        seen.add(name)
        field, kind = series[name]
        try:
            if row["typology"] not in TYPES.values() or not row["territorial_authority"]:
                raise ValueError(f"type '{row['typology']}'")
            if row["value_type"] != kind:
                raise ValueError(f"value type '{row['value_type']}'")
            key = row["territorial_authority"], row["typology"], excel_date(row["period"])
            value = number(row["indicator_value"]) if row["indicator_value"] else None
            # The rural-urban difference can be below zero, where rural land is worth more.
            signed = field == "rural_urban_difference_per_m2"
            if value is not None and value < 0 and not signed:
                raise ValueError(f"value {row['indicator_value']}")
            cells = table.setdefault(key, {"urban_area": row["urban_area"] or None, "flag": None})
            if cells.get(field, value) != value:
                raise ValueError("a second, different figure for the same date")
            # The file writes a ratio of 0 where the cost behind it is blank. No price or ratio can be 0.
            cells[field] = value if signed else value or None
            if row["rud_issue"]:
                cells["flag"] = FLAGS.get(fold(row["rud_issue"]), row["rud_issue"])
        except ValueError as exc:
            skipped.append(f"row {row['_row']} ({row['territorial_authority']}, {name}, {row['typology']}): {exc}")
    if seen != set(series) or not table:
        raise changed(f"the sheet has no rows for {', '.join(sorted(set(series) - seen)) or 'any council'}", book.url)
    return table


def year(text: str | None, option: str) -> int | None:
    if text is None:
        return None
    if not re.fullmatch(r"(19|20)\d{2}", text.strip()):
        raise refuse(f"{option} must be a year as YYYY, not '{text}'.")
    return int(text)


def pick(table: dict[Key, dict[str, Any]], args: argparse.Namespace, what: str, warnings: list[str]) -> tuple[list[Key], str]:
    first, latest = min(key[2] for key in table), max(key[2] for key in table)
    start, end = year(args.since, "--from"), year(args.to, "--to")
    if args.all and (args.area or start or end):
        raise refuse("--all gives the newest figure for every council, so leave out --area, --from and --to.")
    if (start and end and start > end) or (start and start > int(latest[:4])) or (end and end < int(first[:4])):
        raise refuse(f"no figures for those years: {what} run from {first} to {latest}.")
    names = {key[0] for key in table}
    if args.all:
        chosen = sorted(names)
    elif not args.area and "New Zealand" in names:
        chosen = ["New Zealand"]
    elif not args.area:
        raise refuse(f"there is no national figure for {what}: give --area with a council, or --all.")
    else:
        chosen = []
        for wanted in args.area:
            wanted = "Hutt City" if fold(wanted) in HUTT else wanted
            chosen += [name for name in choose_areas(wanted, names, f"council in the {what}", warnings) if name not in chosen]
    typed = getattr(args, "type", None)
    types = [TYPES[one] for one in typed] if typed else list(TYPES.values())
    keys: list[Key] = []
    older = 0
    for area in chosen:
        for kind in types:
            dates = sorted(key[2] for key in table if key[:2] == (area, kind))
            if not dates:
                if typed:
                    warnings.append(f"The source has no {area} figures for {kind.lower()}.")
                continue
            if start or end:
                mine = [one for one in dates if (start or 0) <= int(one[:4]) <= (end or 9999)]
                if not mine:
                    warnings.append(f"No {area} figure for {kind.lower()} in those years; the source has {', '.join(dates)}.")
                elif what == NEW_BUILD_WORDS:
                    asked = range(max(start or 0, int(first[:4])), min(end or 9999, int(latest[:4])) + 1)
                    gaps = [str(one) for one in asked if str(one) not in {when[:4] for when in mine}]
                    if gaps:
                        warnings.append(f"The source has no {area} figure for {kind.lower()} in {', '.join(gaps)}.")
            else:
                mine = dates[-1:]
                if args.all and mine[0] != latest:
                    older += 1
                elif what == NEW_BUILD_WORDS and mine[0] != latest:
                    warnings.append(f"The newest {area} figure for {kind.lower()} is for {mine[0]}, not {latest}.")
            keys += [(area, kind, one) for one in mine]
    if older and what == NEW_BUILD_WORDS:
        warnings.append(f"{older} of these {len(keys)} figures are older than {latest}, because the source has nothing newer for that council and dwelling type. Check each date.")
    if end and end > int(latest[:4]):
        warnings.append(f"The newest figures are for {latest}, so nothing later is included.")
    return keys, latest


NEW_BUILD_WORDS = "new-build prices and costs"


def publication_date(book: Workbook, warnings: list[str]) -> str | None:
    for line in book.text("Instructions"):
        found = re.search(r"Publication date:\s*(\d{1,2} \w+ \d{4})", line)
        if found:
            try:
                return datetime.strptime(found[1], "%d %B %Y").date().isoformat()
            except ValueError:
                break
    warnings.append("The workbook doesn't give a publication date.")
    return None


def handle(args: argparse.Namespace) -> dict[str, Any]:
    skipped: list[str] = []
    warnings: list[str] = []
    url = workbook_link(fetch_page(PAGE), PAGE, LINK)
    book = Workbook(fetch_file(url), url)
    retrieved = now()
    published = publication_date(book, warnings)
    results: list[dict[str, Any]] = []
    if args.command == "new-builds":
        table = read(book, NEW_BUILDS, skipped)
        keys, latest = pick(table, args, NEW_BUILD_WORDS, warnings)
        for key in keys:
            row = {"area": key[0], "urban_area": table[key]["urban_area"], "dwelling_type": key[1], "date": key[2]}
            row.update({field: table[key].get(field) for field, _kind in NEW_BUILDS.values()})
            absent = [field for field, _kind in NEW_BUILDS.values() if row[field] is None]
            if absent:
                row["note"] = f"not published: {', '.join(absent)}"
            results.append(row)
        figures = ("averages for the year ending on each date, in NZ dollars per square metre of floor area, for homes sold within 5 years of being built; the ratio is sale price divided by construction cost, as published. "
                   "Construction cost is the building consent value plus 30%")
        warnings = stale_warning(latest, 24, "new-build figures") + warnings
        warnings.append("Construction costs are averages from building consents, not quotes. The ministry advises caution when comparing the ratio between cities.")
    else:
        table = read(book, RURAL_URBAN, skipped)
        keys, latest = pick(table, args, "rural-urban land price differences", warnings)
        for key in keys:
            row = {"area": key[0], "urban_area": table[key]["urban_area"], "valuation_date": key[2]}
            row.update({field: table[key].get(field) for field, _kind in RURAL_URBAN.values()})
            row["quality_flag"] = table[key]["flag"]
            results.append(row)
            if not (args.since or args.to) and (today().year - int(key[2][:4])) * 12 + today().month - int(key[2][5:7]) > 42:
                warnings.append(f"STALE: the newest {key[0]} figure is for {key[2]}; new ones normally follow the council's three-yearly valuations.")
        figures = ("urban land value compared with rural land value close to the edge of town, modelled by the ministry after allowing for location, slope, incomes and development cost: "
                   "rural_urban_ratio 2 means urban land is worth twice as much per square metre; the difference is in NZ dollars per square metre, and below zero where rural land is worth more")
        if len({row["valuation_date"] for row in results}) > 1 and not (args.since or args.to):
            warnings.append("These councils were valued at different dates, so compare them with care.")
    return envelope(results, url=url, publisher=PUBLISHER, licence=LICENCE, retrieved_at=retrieved, latest=latest, warnings=warnings, skipped=skipped,
                    latest_data_meaning="newest date in this set of figures; each result has its own date", published=published, figures=figures, source_page=PAGE)


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    def money(value: Any) -> str:
        return "not published" if value is None else f"{'-' if value < 0 else ''}${abs(value):,.2f}/m2"

    for row in payload["results"]:
        if args.command == "new-builds":
            ratio = "not published" if row["price_cost_ratio"] is None else row["price_cost_ratio"]
            print(f"{row['area']}, {row['dwelling_type']}, {row['date']}: sold for {money(row['sale_price_per_m2'])}, "
                  f"construction cost {money(row['construction_cost_per_m2'])}, price-cost ratio {ratio}")
        else:
            ratio = "not published" if row["rural_urban_ratio"] is None else row["rural_urban_ratio"]
            print(f"{row['area']}, valued {row['valuation_date']}: urban to rural land value ratio {ratio}, difference {money(row['rural_urban_difference_per_m2'])}"
                  + (f" [{row['quality_flag']}]" if row["quality_flag"] else ""))


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    builds = sub.add_parser("new-builds", help="sale price and construction cost per square metre of recently built homes, and their ratio")
    builds.add_argument("--type", action="append", choices=tuple(TYPES), help="repeat for several; all types if left out")
    land = sub.add_parser("rural-urban", help="how much more urban land is worth than rural land at the edge of town")
    for command in (builds, land):
        command.add_argument("--area", action="append", help="council, or New Zealand for new-builds; repeat to compare")
        command.add_argument("--all", action="store_true", help="newest figure for every council")
        command.add_argument("--from", dest="since", metavar="YYYY", help="first year")
        command.add_argument("--to", metavar="YYYY", help="last year")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=PAGE, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
