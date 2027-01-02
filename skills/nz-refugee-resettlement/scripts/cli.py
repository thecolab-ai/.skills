#!/usr/bin/env python3
"""Refugee settlement and arrivals, from Immigration New Zealand's refugee and protection statistics pack."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime
from typing import Any

from figurenz import (
    ROOT, ArgumentParser, Grid, SkillError, Table, dated, fold, grid, limited, match_name, match_place, number, open_workbook, pick_years,
    positive_int, run, sheet_rows, text, warn,
)
from workbook import Workbook

TABLE = Table(
    query="refugee quota programme arrivals settlement",
    title=r"Migration - Refugee Quota Programme arrivals by location of settlement Year ended June \d{4}-\d{4}",
    provider="Immigration New Zealand",
    slug="XkEVpFM8QOIbtEqe",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Immigration New Zealand, republished by Figure.NZ"
BASIS = "People, by year ended 30 June. Asylum claims are not included."
FINANCIAL_YEAR = re.compile(r"(\d{4})-(\d\d)")
SETTLEMENT = "refugee quota settlement by region"
ROUTES = {
    "quota": ("refugee quota arrivals by nationality", "", "refugee quota"),
    "family": ("refugee family support category arrivals by nationality", "", "Refugee Family Support Category"),
    "sponsored": ("community organisation refugee sponsorship", "arrivals in new zealand by nationality", "Community Organisation Refugee Sponsorship"),
}
OTHER_NAMES = {
    "Burma": "Myanmar", "Türkiye": "Turkey", "DRC": "D.R. of Congo", "DR Congo": "D.R. of Congo", "Democratic Republic of Congo": "D.R. of Congo",
    "Democratic Republic of the Congo": "D.R. of Congo", "PNG": "Papua New Guinea",
}
GAP = "left blank by the source; not a zero"
MAX_AGE_DAYS = 480  # the year to June 2026 was out by July 2026


def table_under(rows: list[tuple[int, dict[int, object]]], title: str, subtitle: str = "") -> Grid:
    """The table below this title; the sheet stacks a dozen of them, each with its own heading row."""
    at = [index for index, (_, cells) in enumerate(rows) if fold(cells.get(1)) == fold(title)]
    if len(at) != 1:
        raise SkillError(6, f"source schema changed: found {len(at)} tables titled {title!r}")
    start = at[0] + 1
    if subtitle:
        if start >= len(rows) or fold(rows[start][1].get(2)) != fold(subtitle):
            raise SkillError(6, f"source schema changed: {title!r} does not open with {subtitle!r}")
        start += 1
    if start >= len(rows) or not FINANCIAL_YEAR.fullmatch(text(rows[start][1].get(2))):
        raise SkillError(6, f"source schema changed: {title!r} is not followed by years")
    # Sponsorship runs straight into a second table, so stop after the total.
    end = next((index for index in range(start, len(rows)) if fold(rows[index][1].get(1)) == "total"), None)
    if end is None:
        raise SkillError(6, f"source schema changed: {title!r} has no total")
    found = grid(rows[start:end + 1], FINANCIAL_YEAR, title, labels=1)
    names = [label for (label,), _ in found.rows]
    if names[-1:] != ["Total"] or len(set(names)) != len(names):
        raise SkillError(6, f"source schema changed: {title!r} has a gap or a repeated row")
    return found


def read(book: Workbook) -> dict[str, Any]:
    rows = list(sheet_rows(book, "Sheet1"))
    upto = next((found[1] for _, cells in rows[:12] if (found := re.fullmatch(r"Current to (\d{1,2} \w+ \d{4})", text(cells.get(1))))), None)
    try:
        current = datetime.strptime(upto or "", "%d %B %Y").date()
    except ValueError as exc:
        raise SkillError(6, "source schema changed: the sheet does not say what date it is current to") from exc
    return {"current": current, "settlement": table_under(rows, SETTLEMENT), **{route: table_under(rows, title, sub) for route, (title, sub, _) in ROUTES.items()}}


def chosen_years(found: Grid, current: date, args: argparse.Namespace, meta: dict[str, Any]) -> list[tuple[int, int]]:
    """(year ended, column) for the years asked for."""
    years = {int(label[:4]) + 1: (int(label[:4]) + 1, column) for column, label in found.columns.items()}
    dated(meta, current, MAX_AGE_DAYS, "figure")
    picked = pick_years(args.year, years, financial=True)
    if any(date(year, 6, 30) > current for year, _ in picked):
        warn(meta, f"The newest year is not complete: the source is current to {current.isoformat()}.")
    return picked


def answer(found: Grid, names: list[str], picked: list[tuple[int, int]], what: str, blank: Any, extra: dict[str, Any]) -> list[dict[str, Any]]:
    cells = {label: values for (label,), values in found.rows}
    out = []
    for name in names:
        for year, column in picked:
            cell = cells[name].get(column)
            value, note = number(cell)
            if not text(cell):
                note = blank(cells, name, column)
            out.append({what: name, **extra, "year": f"{year - 1}/{year % 100:02d}", "year_ended": f"{year}-06-30", "value": value, "unit": "people", "note": note})
    return out


def cmd_settlement(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    found: Grid = data["settlement"]
    picked = chosen_years(found, data["current"], args, meta)
    names = [label for (label,), _ in found.rows]
    meta["basis"] += " Quota refugees by the place they were settled in; the source calls these regions, but most are single towns or cities."
    if args.place is not None and args.place != "all":
        key = fold(args.place)
        names = ["Total"] if key in ("total", "nz", "new zealand") else [match_place(args.place, [name for name in names if name != "Total"], "place", {})]

    def blank(cells: dict[str, Any], name: str, column: int) -> str:
        total = number(cells["Total"].get(column))[0]
        rest = sum(number(values.get(column))[0] or 0 for place, values in cells.items() if place != "Total")
        return "left blank by the source; the other places add up to the national total" if total is not None and rest == total else GAP

    return limited(answer(found, names, picked, "place", blank, {}), args.limit, meta)


def cmd_arrivals(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    found: Grid = data[args.route]
    picked = chosen_years(found, data["current"], args, meta)
    names = [label for (label,), _ in found.rows]
    meta["basis"] += " The source leaves a nationality blank when it is under five and counts it in Other."
    if args.nationality is not None and args.nationality != "all":
        spelt = {**OTHER_NAMES, **{name: full for name, short in OTHER_NAMES.items() if short == "D.R. of Congo" for full in names if fold(full).startswith("democratic republic of")}}
        spelt.update({"D.R. of Congo": full for full in names if fold(full).startswith("democratic republic of")})
        try:
            name = match_name(args.nationality, names, "nationality", aliases=spelt)
        except SkillError as exc:
            raise SkillError(2, f"{exc}. A nationality with fewer than five people in every year is counted in Other and usually not named") from exc
        if name == "Congo":
            warn(meta, "The source lists Congo and D.R. of Congo separately; this is Congo.")
        names = [name]

    def blank(cells: dict[str, Any], name: str, column: int) -> str:
        total = number(cells["Total"].get(column))[0]
        if name != "Total" and total is not None and not number(cells.get("Other", {}).get(column))[0]:
            # Nothing is counted in Other, so nobody can be hidden there.
            rest = sum(number(values.get(column))[0] or 0 for label, values in cells.items() if label != "Total")
            if rest == total:
                return "left blank by the source; the others add up to the total, so none were counted"
        if name in ("Other", "Total") or cells.get("Other", {}).get(column) is None:
            return GAP
        return "fewer than five, perhaps none; any are counted in Other"

    return limited(answer(found, names, picked, "nationality", blank, {"route": ROUTES[args.route][2]}), args.limit, meta)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Refugees settled in New Zealand by place, and arriving by nationality", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--year", help="latest (default), all, 2025/26, 2026 (the June it ends in) or 2016-2026")
        command.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    add("settlement", cmd_settlement, "quota refugees by the place they were settled in").add_argument("--place", help="one place, total, or all (default)")
    arrivals = add("arrivals", cmd_arrivals, "refugees arriving by nationality")
    arrivals.add_argument("--nationality", help="one nationality, total, or all (default)")
    arrivals.add_argument("--route", choices=tuple(ROUTES), default="quota", help="refugee quota (default), family support, or community sponsorship")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
