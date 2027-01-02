#!/usr/bin/env python3
"""Students in the Ongoing Resourcing Scheme (ORS), from the Ministry of Education's yearly workbook."""
from __future__ import annotations

import argparse
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, Grid, SkillError, Table, columns_by_year, dated, grid, limited, match_name, match_place,
    number, open_workbook, pick_years, positive_int, run, sheet_rows, warn,
)
from workbook import Workbook

TABLE = Table(
    query="ongoing resourcing scheme territorial authority",
    title=r"Education - Students involved with the Ongoing Resourcing Scheme by territorial authority \d{4}-\d{4}",
    provider="Ministry of Education",
    slug="DSyZb3quJZjETB3H",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = (
    "Students in ORS on 1 July of each year. Total already includes every level of need. "
    "The Extension group began in 2010; it is left out for years where the source has no figure."
)
SHEETS = {
    "district": "Territorial Authority", "region": "Regional Council",
    "age": "Student Age", "gender": "Student Gender", "ethnicity": "Student Ethnicity",
}
NEEDS = {"high": "High Need", "very-high": "Very High Need", "extension": "Extension", "total": "Total"}
MAX_AGE_DAYS = 530  # a 1 July count comes out about November, so the next is due within 17 months
NATIONAL = {"New Zealand": "Total", "NZ": "Total", "national": "Total"}


def read(book: Workbook) -> dict[str, Grid]:
    grids = {}
    for kind, sheet in SHEETS.items():
        table = grid(sheet_rows(book, sheet), YEAR, f"sheet {sheet!r}", labels=2)
        if "Total" not in {labels[0] for labels, _ in table.rows}:
            raise SkillError(6, f"source schema changed: sheet {sheet!r} has no Total")
        unknown = {labels[1] for labels, _ in table.rows} - set(NEEDS.values())
        if unknown:
            raise SkillError(6, f"source schema changed: unknown level of need {sorted(unknown)}")
        grids[kind] = table
    return grids


def blank_note(cells: dict[str, object]) -> str:
    """Why a cell is blank. The source never prints a zero, so a blank with everyone else accounted for means none."""
    counted = [value for need, value in cells.items() if need != "Total" and isinstance(value, int)]
    if not any(isinstance(value, int) for value in cells.values()):
        return "left blank by the source for every level of need; it never prints a zero, so this most likely means none"
    if isinstance(cells.get("Total"), int) and all(value is None or isinstance(value, int) for value in cells.values()) and sum(counted) == cells["Total"]:
        return "left blank by the source, which never prints a zero; the other levels add up to the Total, so none were counted"
    return "left blank by the source; not a zero"


def doubt(name: str, year: str, cells: dict[str, object]) -> str | None:
    """A warning when a place's levels of need don't add up to its own Total."""
    total, levels = cells.get("Total"), {need: value for need, value in cells.items() if need != "Total" and isinstance(value, int)}
    if not isinstance(total, int) or sum(levels.values()) == total or not all(value is None or isinstance(value, int) for value in cells.values()):
        return None
    culprit = [need for need, value in levels.items() if sum(levels.values()) - value == total]
    return (f"DOUBTFUL: for {name} in {year} the source's levels of need add to {sum(levels.values()):,}, but its Total is {total:,}."
            + (f" Leaving out {culprit[0]} ({levels[culprit[0]]:,}) fits, so don't rely on that figure." if len(culprit) == 1 else ""))


def records(args: argparse.Namespace, meta: dict[str, Any], table: Grid, kind: str, wanted: str | None) -> list[dict[str, Any]]:
    """Rows for one place or group, or for all of them."""
    years = columns_by_year(table)
    place_cells: dict[str, dict[str, dict[int, object]]] = {}
    for (name, need), values in table.rows:
        place_cells.setdefault(name, {})[need] = values
    doubts: dict[str, None] = {}
    dated(meta, date(max(years), 7, 1), MAX_AGE_DAYS, "count")
    out = []
    for (name, need), values in table.rows:
        if (wanted and name != wanted) or (args.need != "all" and need != NEEDS[args.need]):
            continue
        for column in pick_years(args.year, years):
            if need == "Extension" and column not in values and args.need == "all":
                continue  # not applicable: this group began in 2010 and its figures stop some years later
            cells = {level: found.get(column) for level, found in place_cells[name].items()}
            value, note = number(values.get(column))
            if note and values.get(column) is None:
                note = "not applicable: no Extension figure for this year; not a zero" if need == "Extension" else blank_note(cells)
            odd = doubt(name, table.columns[column], cells)
            if odd:
                doubts[odd] = None
            if kind not in ("district", "region"):
                place = {kind: name}
            elif name == "Total":
                place = {"area": "New Zealand", "area_type": "national"}
            else:
                place = {"area": name, "area_type": kind}
            out.append({**place, "year_at_1_july": int(table.columns[column]), "level_of_need": need, "value": value, "unit": "students", "note": note})
    for message in doubts:
        warn(meta, message)
    return limited(out, args.limit, meta)


def cmd_students(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    kind = "region" if args.region else "district"
    grids = open_workbook(TABLE, meta, read)
    names = [labels[0] for labels, _ in grids[kind].rows]
    asked = args.region or args.district or "New Zealand"
    aliases = {**NATIONAL, "Auckland": "Auckland Region"}
    wanted = None if asked == "all" else match_place(asked, names, kind, aliases)
    return records(args, meta, grids[kind], kind, wanted)


def cmd_breakdown(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    table = open_workbook(TABLE, meta, read)[args.by]
    wanted = match_name(args.group, [labels[0] for labels, _ in table.rows], args.by, aliases=NATIONAL) if args.group else None
    if args.by == "ethnicity":
        meta["basis"] += " The published ethnic groups add up to Total, so each student is in one group."
    return records(args, meta, table, args.by, wanted)


def cmd_places(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    grids = open_workbook(TABLE, meta, read)
    dated(meta, date(max(columns_by_year(grids["district"])), 7, 1), MAX_AGE_DAYS, "count")
    return [{"kind": kind, "name": name} for kind in ("region", "district") for name in dict.fromkeys(labels[0] for labels, _ in grids[kind].rows)]


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Students in New Zealand's Ongoing Resourcing Scheme (ORS)", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    def add_filters(command: argparse.ArgumentParser) -> None:
        command.add_argument("--need", choices=(*NEEDS, "all"), default="all", help="level of need (default all, shown separately)")
        command.add_argument("--year", help="latest (default), all, 2019 or 2015-2025")
        command.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")

    students = add("students", cmd_students, "students by place; New Zealand if no place is given")
    place = students.add_mutually_exclusive_group()
    place.add_argument("--district", help="district, city or Auckland local board, or all")
    place.add_argument("--region", help="region, or all")
    add_filters(students)
    breakdown = add("breakdown", cmd_breakdown, "national students by age, gender or ethnicity")
    breakdown.add_argument("--by", choices=("age", "gender", "ethnicity"), required=True)
    breakdown.add_argument("--group", help="one group, for example --by ethnicity --group Māori")
    add_filters(breakdown)
    add("places", cmd_places, "place names the source uses")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
