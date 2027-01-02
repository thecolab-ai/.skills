#!/usr/bin/env python3
"""Yearly road crash and casualty counts, from the Ministry of Transport's Annual Crash Statement."""
from __future__ import annotations

import argparse
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, SkillError, Table, dated, fold, limited, match_name, match_place, number, open_workbook, pick_years,
    positive_int, run, sheet_rows, text, warn,
)
from workbook import Workbook

TABLE = Table(
    query="crashes by road type time of the week",
    title=r"Transport - Crashes by road type by time of the week \d{4}-\d{4}",
    provider="Ministry of Transport",
    slug="WWP1J23wQ0YjyNX6",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Transport, republished by Figure.NZ"
BASIS = "Injury crashes involving a motor vehicle on a public road."
CRASHES = (
    "Counts are crashes, each placed by its worst injury. Death-or-serious-injury crashes are the fatal and serious ones together, "
    "so don't add them to either."
)
PEOPLE = "Counts are people. Deaths-or-serious-injuries are both together, so don't add them to either."
HOLIDAY_NOTES = {
    "Christmas New Year": "Christmas New Year begins in December of the year stated and runs into January; its length varies.",
    "Easter": "Easter runs from 4 pm Thursday to 6 am Tuesday.",
    "Labour Weekend": "Labour Weekend runs from 4 pm Friday to 6 am Tuesday.",
    "Sovereign's Birthday": "Sovereign's Birthday (King's or Queen's) runs from 4 pm Friday to 6 am Tuesday.",
    "Matariki": "Matariki, from 2022, runs from 4 pm Thursday to 6 am Monday.",
}
HOLIDAY_NAMES = {
    "Christmas": "Christmas New Year", "New Year": "Christmas New Year", "Labour Day": "Labour Weekend", "King's Birthday": "Sovereign's Birthday",
    "Queen's Birthday": "Sovereign's Birthday", "Kings Birthday Weekend": "Sovereign's Birthday", "Queens Birthday Weekend": "Sovereign's Birthday",
}
MODE_NAMES = {
    "Bicycle": "Cyclist", "Cyclists": "Cyclist", "Bike": "Cyclist", "Cycling": "Cyclist", "Pedestrians": "Pedestrian", "Walking": "Pedestrian",
    "Motorbike": "Motorcycle/Moped", "Motorcyclist": "Motorcycle/Moped", "Moped": "Motorcycle/Moped", "SUV": "Car/Wagon/SUV", "Ute": "Van/Ute",
}
MAX_AGE_DAYS = 800  # 2024 came out in February 2026

# Sheet -> the columns that describe a row, after the year.
CRASH_SHEETS = {
    ("road_type",): "National Road type",
    ("holiday",): "National Holidays",
    ("weekend",): "National Weekends Weekdays",
    ("region",): "Region",
    ("region", "road_type"): "Region Road type",
    ("region", "holiday"): "Region Holidays",
    ("region", "weekend"): "Region Weekends Weekdays",
    ("district",): "TA",
    ("district", "road_type"): "TA Road type",
    ("district", "holiday"): "TA Holidays",
    ("district", "weekend"): "TA Weekends Weekdays",
    ("holiday", "road_type"): "Road type Holidays",
    ("weekend", "road_type"): "Road type Weekends Weekdays",
}
PEOPLE_SHEETS = {
    ("mode",): "Transport mode",
    ("mode", "age"): "Transport mode Age group",
    ("mode", "gender"): "Transport mode Gender",
    ("age",): "Age group",
    ("gender", "age"): "Age group Gender",
    ("gender",): "Gender",
}
HEADINGS = {
    "region": "Region", "district": "TLA", "holiday": "Holiday", "weekend": "Weekend", "road_type": "Road type", "mode": "Transport mode",
    "age": "Age group", "gender": "Gender",
}
COUNTS = {
    "crashes": ("fatal crashes", "DSI crashes", "serious crashes", "minor crashes"),
    "people": ("fatalities", "DSIs", "serious injuries", "minor injuries"),
}
FIELDS = {
    "crashes": ("fatal", "death_or_serious_injury", "serious", "minor"),
    "people": ("killed", "killed_or_seriously_injured", "seriously_injured", "minor_injuries"),
}

Counts = list[object]


def read(book: Workbook) -> dict[str, Any]:
    """'crashes' / 'people' -> describing columns -> (year, labels...) -> the four counts."""
    data: dict[str, Any] = {"skipped": []}
    for unit, sheets in (("crashes", CRASH_SHEETS), ("people", PEOPLE_SHEETS)):
        data[unit] = {}
        for keys, sheet in sheets.items():
            rows = list(sheet_rows(book, sheet))
            want = [HEADINGS[key] for key in keys] + [f"Number of {name}" for name in COUNTS[unit]]
            width = len(want) + 1
            heads = [text(rows[0][1].get(column)) for column in range(1, width + 1)] if rows else []
            if heads[1:] != want or "year" not in heads[0].lower():
                raise SkillError(6, f"source schema changed: sheet {sheet!r} is headed {heads}")
            found: dict[tuple[str, ...], Counts] = {}
            for line, cells in rows[1:]:
                labels = [text(cells.get(column)) for column in range(1, len(keys) + 2)]
                if not YEAR.fullmatch(labels[0]) or not all(labels) or tuple(labels) in found:
                    data["skipped"].append(f"{sheet} row {line}")
                    continue
                if "age" in keys and labels[1 + keys.index("age")] == "100":
                    labels[1 + keys.index("age")] = "100+"
                found[tuple(labels)] = [cells.get(column) for column in range(len(keys) + 2, width + 1)]
            if not found:
                raise SkillError(6, f"source schema changed: sheet {sheet!r} has no rows")
            data[unit][keys] = found
    return data


def add_up(rows: list[Counts]) -> Counts | None:
    if not rows or not all(isinstance(value, int) for row in rows for value in row):
        return None
    return [sum(column) for column in zip(*rows)]  # type: ignore[arg-type]


def is_complete(tables: dict[tuple[str, ...], Any], keys: tuple[str, ...], unit: str, year: str, holiday: str | None) -> bool:
    """True when a sheet's rows for a year (and holiday) add up to the matching national figure, so a missing row means none."""
    if holiday:
        if len(keys) == 1:
            return False
        whole, at = tables[("holiday",)], 1 + keys.index("holiday")
        return add_up([row for labels, row in tables[keys].items() if labels[0] == year and labels[at] == holiday]) == whole.get((year, holiday))
    if len(keys) == 1:  # check it against another sheet that covers everyone, never against itself
        base = {"road_type": ("weekend",), "age": ("gender", "age"), "gender": ("mode",)}.get(keys[0], ("road_type",) if unit == "crashes" else ("gender",))
    else:
        base = ("road_type",) if unit == "crashes" else ("age",) if "age" in keys else ("gender",)
    totals = [add_up([row for labels, row in tables[key].items() if labels[0] == year]) for key in (keys, base)]
    return totals[0] is not None and totals[0] == totals[1]


def query(args: argparse.Namespace, meta: dict[str, Any], unit: str, asked: dict[str, str | None]) -> list[dict[str, Any]]:
    """Rows for the chosen characteristics. asked maps each to a name or 'all'; None leaves it out."""
    data = open_workbook(TABLE, meta, read)
    tables = data[unit]
    if data["skipped"]:
        warn(meta, f"PARTIAL: {len(data['skipped'])} source rows were unreadable or repeated and left out: {'; '.join(data['skipped'][:5])}")
    given = {key for key, value in asked.items() if value is not None}
    # With nothing to split by, add up a sheet whose rows cover every crash or casualty.
    keys = next((keys for keys in tables if set(keys) == given), None)
    if not given:
        keys = ("road_type",) if unit == "crashes" else ("gender",)
    if keys is None:
        raise SkillError(2, f"the source has no table combining {', '.join(sorted(given)).replace('_', ' ')}. It combines: "
                         + "; ".join(" with ".join(pair).replace("_", " ") for pair in tables if len(pair) > 1))
    table = tables[keys]
    years = {int(labels[0]): labels[0] for labels in table}
    dated(meta, date(max(years), 12, 31), MAX_AGE_DAYS, "calendar year")
    chosen: list[list[str]] = []
    for index, key in enumerate(keys, 1):
        names = sorted({labels[index] for labels in table}, key=lambda name: (name in ("Unknown", "Other", "Other/Unknown"), int(name.split("-")[0].strip("+")) if key == "age" else 0, name))
        wanted = asked.get(key)
        if wanted is None or fold(wanted) == "all":
            chosen.append(names)
        elif key in ("region", "district"):
            chosen.append([match_place(wanted, names, key, {})])
        elif key == "age" and wanted.isdigit():
            chosen.append([age for age in names if (int(age.split("-")[0].strip("+")) <= int(wanted) <= (int(age.split("-")[1]) if "-" in age else 130))])
        else:
            chosen.append([match_name(wanted, names, key.replace("_", " "), aliases={**HOLIDAY_NAMES, **MODE_NAMES})])
        if not chosen[-1]:
            raise SkillError(2, f"unknown {key} {wanted!r}. Choose from: {'; '.join(names)}")
    if "holiday" in keys:
        meta["basis"] += " " + " ".join(HOLIDAY_NOTES.get(name, "") for name in chosen[keys.index("holiday")]).strip()
    if "age" in keys:
        meta["basis"] += " People of unknown age are left out of every age table."
    combos: list[tuple[str, ...]] = [()]
    for names in chosen:
        combos = [(*combo, name) for combo in combos for name in names]

    out: list[dict[str, Any]] = []
    picked = pick_years(args.year, years)
    if not given:
        for year in picked:
            total = add_up([row for labels, row in table.items() if labels[0] == year])
            out.append(record({"area": "New Zealand"} if unit == "crashes" else {}, year, total or [None] * 4, unit,
                              f"added up from the published {keys[0].replace('_', ' ')} rows, which cover every one" if total else "not every published row has a number; not a zero"))
        return limited(out, args.limit, meta)
    absent: list[str] = []
    complete: dict[tuple[str, str | None], bool] = {}
    for combo in combos:
        place = {} if unit == "people" or {"region", "district"} & set(keys) else {"area": "New Zealand"}
        described = {**place, **dict(zip(keys, combo))}
        if "weekend" in described:
            described["time_of_week"] = {"Yes": "weekend", "No": "weekday"}.get(described["weekend"], described["weekend"])
            del described["weekend"]
        for year in picked:
            row, note = table.get((year, *combo)), None
            holiday = combo[keys.index("holiday")] if "holiday" in keys else None
            if row is None and holiday and (year, holiday) not in tables[("holiday",)]:
                absent.append(f"{holiday} {year}")
                continue
            if row is None:
                if (year, holiday) not in complete:
                    complete[year, holiday] = is_complete(tables, keys, unit, year, holiday)
                if complete[year, holiday]:
                    row, note = [0] * 4, "the source has no row for this; its other rows add up to the national figure, so none were recorded"
                else:
                    row, note = [None] * 4, "the source has no row for this; not a zero"
            out.append(record(described, year, row, unit, note))
    if absent:
        names = list(dict.fromkeys(absent))
        warn(meta, f"No such holiday period in the source: {', '.join(names[:5])}{' and more' if len(names) > 5 else ''}.")
    return limited(out, args.limit, meta)


def record(described: dict[str, Any], year: str, row: Counts, unit: str, note: str | None) -> dict[str, Any]:
    values = [number(value) for value in row]
    odd = "; ".join(f"{name.replace('_', ' ')}: {why}" for name, (_, why) in zip(FIELDS[unit], values) if why)
    return {**described, "year": int(year), **{name: value for name, (value, _) in zip(FIELDS[unit], values)}, "unit": unit, "note": note or odd or None}


def cmd_crashes(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    meta["basis"] += " " + CRASHES
    weekend = {"weekend": "Yes", "weekday": "No", "all": "all", None: None}[args.time_of_week]
    return query(args, meta, "crashes", {"region": args.region, "district": args.district, "road_type": args.road_type, "weekend": weekend})


def cmd_holidays(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    meta["basis"] += " " + CRASHES
    return query(args, meta, "crashes", {"region": args.region, "district": args.district, "road_type": args.road_type, "holiday": args.holiday})


def cmd_casualties(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    meta["basis"] += " New Zealand only: the source has no casualties by area. " + PEOPLE
    return query(args, meta, "people", {"mode": args.mode, "age": args.age, "gender": args.gender})


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="New Zealand road crashes and casualties by year", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str, areas: bool = True) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        if areas:
            place = command.add_mutually_exclusive_group()
            place.add_argument("--region", help="region, or all")
            place.add_argument("--district", help="district or city, or all")
            command.add_argument("--road-type", help="Motorway, Open Road State Highway, Other Open Road, Urban State Highway, Other Urban, Other, or all")
        command.add_argument("--year", help="latest (default), all, 2019 or 2015-2024")
        command.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    add("holidays", cmd_holidays, "crashes in each holiday period").add_argument("--holiday", default="all", help="Christmas, Easter, Matariki, King's Birthday, Labour Weekend, or all (default)")
    add("crashes", cmd_crashes, "crashes over whole years").add_argument("--time-of-week", choices=("weekday", "weekend", "all"))
    casualties = add("casualties", cmd_casualties, "people killed or injured, New Zealand only", areas=False)
    casualties.add_argument("--mode", help="how they were travelling: car, cyclist, pedestrian, motorcycle, truck, van, bus, or all")
    casualties.add_argument("--age", help="an age such as 17, a group such as 15-19, or all")
    casualties.add_argument("--gender", help="Female, Male, Unknown, or all")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
