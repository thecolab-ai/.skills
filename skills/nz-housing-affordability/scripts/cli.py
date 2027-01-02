#!/usr/bin/env python3
"""Official housing affordability: price-to-income ratio, change in affordability, and rent as a share of income."""
from __future__ import annotations

import argparse
from typing import Any

from core import Parser, changed, envelope, fetch_file, fetch_page, fold, now, refuse, run
from periods import choose_areas, month, months_from, number, spans, stale_warning
from xlsx import Workbook, excel_date, workbook_link

NAME = "nz-housing-affordability"
SITE = "https://www.hud.govt.nz/stats-and-insights/"
LOCAL_PAGE = SITE + "local-housing-statistics/about-the-local-housing-statistics-dashboard"
CHANGE_PAGE = SITE + "change-in-housing-affordability-indicators/about-the-indicators"
LOCAL_LINK = r"/LHS-data-download-[^/?]*\.xlsx(\?|$)"
CHANGE_LINK = r"/CHAI-data-download-[^/?]*\.xlsx(\?|$)"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport (housing website, hud.govt.nz)"
LICENCE = "CC BY 4.0 (mcert.govt.nz/copyright), except third-party material"
DASHBOARDS = {"ratio": SITE + "local-housing-statistics/key-data", "change": SITE + "change-in-housing-affordability-indicators/affordability-indicators"}
AREA_TYPES = {"NZ": "national", "Reg": "region", "TA": "council"}
RATIO = "Timeseries Median-Median ratio"
SHARES = {f"Households whose rent is equal to or more than {n}% of income": f"percent_spending_{n}_or_more" for n in (25, 30, 40, 50)}
INDICATORS = {
    "rent": "Rent affordability index", "deposit": "Deposit affordability index", "mortgage": "Mortgage affordability index",
    "income": "Income index", "rent-price": "Rent price index", "house-price": "House price index", "interest-price": "Interest price index",
}
AFFORDABILITY = ("rent", "deposit", "mortgage")
# One workbook says Hutt City and the other Lower Hutt City.
HUTT = {"hutt", "hutt city", "lower hutt", "lower hutt city"}

Key = tuple[str, str, str]  # area type, area name, month


def key_of(row: dict[str, str], when: str) -> Key:
    if row["area_type"] not in AREA_TYPES or not row["area_name"]:
        raise ValueError(f"area '{row['area_type']}' '{row['area_name']}'")
    return AREA_TYPES[row["area_type"]], row["area_name"], excel_date(row[when])[:7]


def read_local(book: Workbook, theme: str, series: dict[str, str], skipped: list[str]) -> dict[Key, dict[str, Any]]:
    """{key: {field: value}} for some series of the Local Housing Statistics sheet."""
    table: dict[Key, dict[str, Any]] = {}
    seen = set()
    for row in book.table("Metrics", ("date", "area_type", "area_name", "theme", "series", "value", "value_type")):
        if row["theme"] != theme or row["series"] not in series or row["value_type"] == "rank":
            continue
        seen.add(row["series"])
        try:
            key = key_of(row, "date")
            value = number(row["value"]) if row["value"] else None
            if value is not None and (value < 0 or (theme == "Rent Proportion" and value > 1)):
                raise ValueError(f"value {row['value']} is outside its range")
            if value == 0 and theme == "Affordability":  # the source writes 0 where it has no ratio
                value = None
            cells = table.setdefault(key, {})
            if series[row["series"]] in cells and cells[series[row["series"]]] != value:
                raise ValueError("a second, different figure for the same period")
            cells[series[row["series"]]] = value
        except ValueError as exc:
            skipped.append(f"Metrics row {row['_row']} ({row['area_name']}, {row['series']}): {exc}")
    if seen != set(series) or not table:
        raise changed(f"the Metrics sheet has no rows for {', '.join(sorted(set(series) - seen)) or theme}", book.url)
    return table


def drop_stray_start(name: str, table: dict[Key, dict[str, Any]]) -> list[tuple[Key, str]]:
    """Take out a first figure that stands years before the rest and is far off their scale, such as 1.5269 for 1970 before 0.0584 for 1979."""
    strays = []
    for pair in {key[:2] for key in table}:
        periods = sorted(key[2] for key in table if key[:2] == pair)
        if len(periods) < 2 or len(months_from(periods[0], periods[1])) <= 13:
            continue
        key, after = (*pair, periods[0]), table[(*pair, periods[1])]["index"]
        size = table[key]["index"] / after
        if size > 5 or size < 0.2:
            strays.append((key, f"{name}, {key[1]}, {key[2]}: {table[key]['index']} stands alone, and the series starts in {periods[1]} at {after}"))
            del table[key]
    return strays


def read_change(book: Workbook, wanted: list[str], skipped: list[str], strays: list[tuple[Key, str]]) -> dict[str, dict[Key, dict[str, Any]]]:
    """{indicator: {key: {index, change}}}. The source writes 0 for a change with no year before it; that becomes None."""
    label = {INDICATORS[one]: one for one in wanted}
    tables: dict[str, dict[Key, dict[str, Any]]] = {one: {} for one in wanted}
    for row in book.table("Indices", ("quarter", "area_type", "area_name", "index_name", "index_value", "annual_change")):
        if row["index_name"] not in label:
            continue
        try:
            key = key_of(row, "quarter")
            cells = {"index": number(row["index_value"]), "change": number(row["annual_change"]) if row["annual_change"] else None}
            if cells["index"] <= 0:
                raise ValueError(f"index {row['index_value']}")
            table = tables[label[row["index_name"]]]
            if table.setdefault(key, cells) != cells:
                raise ValueError("a second, different figure for the same period")
        except ValueError as exc:
            skipped.append(f"Indices row {row['_row']} ({row['area_name']}, {row['index_name']}): {exc}")
    for one, table in tables.items():
        if not table:
            raise changed(f"the Indices sheet has no '{INDICATORS[one]}' rows", book.url)
        strays += drop_stray_start(INDICATORS[one], table)
        compared, wrong = 0, []
        for key, cells in table.items():
            before = table.get((key[0], key[1], f"{int(key[2][:4]) - 1}{key[2][4:]}"))
            if before is None:
                cells["change"] = None
            elif cells["change"] is not None:
                compared += 1
                if abs(cells["index"] / before["index"] - 1 - cells["change"]) > 0.005:
                    wrong.append(key)
        if not compared:
            raise changed(f"'{INDICATORS[one]}' has no annual changes", book.url)
        if len(wrong) > compared / 20:
            raise changed(f"the annual change in '{INDICATORS[one]}' no longer matches the index, so its unit may have changed", book.url)
        for key in wrong:
            table[key]["change"] = None
            skipped.append(f"{INDICATORS[one]}, {key[1]}, {key[2]}: the annual change does not match the index, so it is left out")
    return tables


def pick(table: dict[Key, Any], args: argparse.Namespace, what: str, step: int, warnings: list[str]) -> tuple[list[Key], str]:
    """The keys asked for and the newest period. step is the months between periods, or 0 for census years."""
    first, latest = min(key[2] for key in table), max(key[2] for key in table)
    start, end = (month(value, option) if value else None for value, option in ((args.since, "--from"), (args.to, "--to")))
    if args.all and (args.area or start or end):
        raise refuse("--all gives the newest figure for every area, so leave out --area, --from and --to.")
    if (start and end and start > end) or (start and start > latest) or (end and end < first):
        raise refuse(f"no figures for that period: {what} run from {first} to {latest}.")
    kinds = {args.area_type} if args.area_type else set(AREA_TYPES.values())
    pool = {key[:2] for key in table if key[0] in kinds}
    if not pool:
        raise refuse(f"{what} have no {args.area_type} figures.")
    if args.all:
        chosen = pool
    else:
        chosen = set()
        for wanted in args.area or ["New Zealand"]:
            names = {name for _kind, name in pool}
            if fold(wanted) in HUTT:
                wanted = next((name for name in names if fold(name) in HUTT), wanted)
            matched = choose_areas(wanted, names, f"area in the {what}", warnings)
            found = {pair for pair in pool if pair[1] in matched}
            if len(found) > 1:
                warnings.append(f"'{wanted}' matches {len(found)} areas: {', '.join(f'{name} ({kind})' for kind, name in sorted(found))}. Name the one you use, or pick one with --area-type.")
            chosen |= found
    keys = []
    for pair in sorted(chosen, key=lambda one: (list(AREA_TYPES.values()).index(one[0]), one[1])):
        periods = sorted(key[2] for key in table if key[:2] == pair)
        if start or end:
            mine = [one for one in periods if (start or first) <= one <= (end or latest)]
            if step:
                wanted_periods = [one for one in months_from(start or first, latest, step) if one <= (end or latest)]
                missing = [one for one in wanted_periods if one not in mine]
                if missing:
                    warnings.append(f"INCOMPLETE: no {pair[1]} figure for {len(missing)} of the {len(wanted_periods)} quarters asked for: {spans(missing, step)}.")
        else:
            mine = periods[-1:]
            if mine[0] != latest:
                warnings.append(f"The newest {pair[1]} figure is for {mine[0]}, not {latest}.")
        keys += [(*pair, one) for one in mine]
    if end and end > latest:
        warnings.append(f"The newest period is {latest}, so nothing later is included.")
    if not any((start or first) <= key[2] <= (end or latest) for key in table):
        known = f"no quarter ends in it. The {what} run from {first} to {latest}" if step else f"the figures are for {', '.join(sorted({key[2][:4] for key in table}))}"
        warnings.append(f"Nothing for that period: {known}.")
    return keys, latest


def percent(value: Any) -> float | None:
    return None if value is None else round(value * 100, 2)


def handle(args: argparse.Namespace) -> dict[str, Any]:
    skipped: list[str] = []
    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    page_url, link = (CHANGE_PAGE, CHANGE_LINK) if args.command == "change" else (LOCAL_PAGE, LOCAL_LINK)
    url = workbook_link(fetch_page(page_url), page_url, link)
    book = Workbook(fetch_file(url), url)
    retrieved = now()
    if args.command == "ratio":
        table = read_local(book, "Affordability", {RATIO: "ratio"}, skipped)
        # Without a period, give the newest quarter that has a ratio. Small councils can lack the last one.
        usable = table if args.since or args.to else {key: cells for key, cells in table.items() if cells["ratio"] is not None}
        keys, latest = pick(usable, args, "price-to-income ratios", 3, warnings)
        results = [{"area": key[1], "area_type": key[0], "quarter_ending": key[2], "price_to_income_ratio": table[key]["ratio"]} for key in keys]
        gaps = [f"{row['area']} {row['quarter_ending']}" for row in results if row["price_to_income_ratio"] is None]
        if gaps:
            warnings.append(f"The source has no ratio for {', '.join(gaps)}. It writes 0 there, which is given here as null.")
        meaning = "median property sale price divided by modelled median yearly household income after tax"
        warnings.append("The ratio uses income after tax, so it is higher than ratios built on income before tax.")
        limit = 5
    elif args.command == "rent-share":
        table = read_local(book, "Rent Proportion", SHARES, skipped)
        if not args.area and not args.all:
            raise refuse("the source has rent shares for councils only: give --area with a council, or --all.")
        keys, latest = pick(table, args, "census rent shares (councils only)", 0, warnings)
        for key in keys:
            row = {"area": key[1], "area_type": key[0], "census_year": int(key[2][:4])}
            row.update({field: percent(table[key].get(field)) for field in SHARES.values()})
            absent = [field for field in SHARES.values() if row[field] is None]
            if absent:
                row["note"] = f"not published: {', '.join(absent)}"
            results.append(row)
        latest = latest[:4]
        meaning = "percent of renting households whose rent takes at least that share of their income, from the census"
        warnings.append("The groups overlap: households at 50% or more are also counted at 40%, 30% and 25%.")
        limit = 0
    else:
        wanted = args.indicator or list(AFFORDABILITY)
        strays: list[tuple[Key, str]] = []
        tables = read_change(book, wanted, skipped, strays)
        latest = ""
        for one in wanted:
            keys, newest = pick(tables[one], args, f"{INDICATORS[one]} figures", 3, notes := [])
            latest = max(latest, newest)
            warnings += [note for note in notes if note not in warnings]
            results += [{"indicator": INDICATORS[one], "area": key[1], "area_type": key[0], "quarter_ending": key[2], "index": tables[one][key]["index"],
                         "annual_change_percent": percent(tables[one][key]["change"])} for key in keys]
        shown_areas = {(row["area_type"], row["area"]) for row in results}
        skipped += [said for key, said in strays if args.since and args.since <= key[2] and key[:2] in shown_areas]
        meaning = ("affordability indexes compare growth in median household income after tax with growth in rents, house prices or mortgage costs; "
                   "a rise means income grew faster, so that cost became more affordable for a median household")
        warnings.append("Use the index only to follow one area over time. The ministry says it cannot show which area is more affordable; use `ratio` for that.")
        if any(row["annual_change_percent"] is None for row in results):
            warnings.append("annual_change_percent is null where there is no figure a year earlier.")
        limit = 5
    if limit:
        late = stale_warning(latest, limit, "figures in the ministry's download")
        warnings = [f"{line} The dashboard itself may show a newer quarter: {DASHBOARDS[args.command]}" for line in late] + warnings
    return envelope(results, url=url, publisher=PUBLISHER, licence=LICENCE, retrieved_at=retrieved, latest=latest, warnings=warnings, skipped=skipped,
                    latest_data_meaning="census year" if args.command == "rent-share" else "last month of the newest quarter",
                    figures=meaning, source_page=page_url)


def show(args: argparse.Namespace, payload: dict[str, Any]) -> None:
    def shown(value: Any, unit: str = "") -> str:
        return "not published" if value is None else f"{value}{unit}"

    if not payload["results"]:
        print("No figures for that period.")
    for row in payload["results"]:
        place = f"{row['area']} ({row['area_type']})"
        if args.command == "ratio":
            print(f"{place}, quarter ending {row['quarter_ending']}: a median home costs {shown(row['price_to_income_ratio'])} times median household income after tax")
        elif args.command == "rent-share":
            print(f"{place}, {row['census_year']} census, renting households paying at least: " + ", ".join(
                f"{field.split('_')[2]}% of income - {shown(row[field], '%')}" for field in SHARES.values()))
        else:
            print(f"{row['indicator']}, {place}, quarter ending {row['quarter_ending']}: {row['index']}, change on a year earlier {shown(row['annual_change_percent'], '%')}")


def build_parser() -> Parser:
    parser = Parser(prog=NAME, description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ratio = sub.add_parser("ratio", help="median house price as a multiple of median household income")
    change = sub.add_parser("change", help="index and yearly change in rent, deposit and mortgage affordability")
    change.add_argument("--indicator", action="append", choices=tuple(INDICATORS), help="repeat for several; the three affordability indexes if left out")
    share = sub.add_parser("rent-share", help="share of renting households paying 25%%, 30%%, 40%% or 50%% of income, from the census")
    for command in (ratio, change, share):
        command.add_argument("--area", action="append", help="New Zealand, a council or (for change) a region; repeat to compare")
        command.add_argument("--area-type", choices=tuple(AREA_TYPES.values()))
        command.add_argument("--all", action="store_true", help="newest figure for every area")
        command.add_argument("--from", dest="since", metavar="YYYY-MM", help="first month")
        command.add_argument("--to", metavar="YYYY-MM", help="last month")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build_parser(), handle, show, argv, source_url=LOCAL_PAGE, publisher=PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
