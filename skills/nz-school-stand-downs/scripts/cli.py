#!/usr/bin/env python3
"""Stand-downs from New Zealand schools, from the Ministry of Education's yearly indicator workbook."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, Grid, SkillError, Table, columns_by_year, dated, fold, grid, limited, match_name, match_place, number,
    open_workbook, pick_years, positive_int, run, sheet_rows,
)
from workbook import Workbook

TABLE = Table(
    query="stand-down rates in schools by region",
    title=r"Education - Age-standardised stand-down rates in schools by region \d{4}-\d{4}",
    provider="Ministry of Education",
    slug="NhzacdYKNl0k600b",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = (
    "Stand-downs in calendar years from state, state-integrated and charter schools, for students aged 5 to 19. Cases are events, so a "
    "student stood down twice counts twice. Rates are age-standardised to the newest year: use them to compare, not to work out cases."
)
MEASURES = {"rate": ("Age-standardised rates", "stand-downs per 1,000 students, age-standardised"), "cases": ("Number of cases", "stand-downs")}
GROUPS = {"ethnicity": "2. Ethnicity", "gender": "3. Gender", "reason": "7. Behaviour", "equity-group": "8. EQI Group", "equity-band": "9. EQI Band"}
NOTES = {
    "ethnicity": "A student is counted in every ethnic group they belong to, so groups add to more than the total.",
    "reason": "The reason is the school's own category and shows how schools responded, not how all students behaved.",
    "equity-group": "Fewer, Moderate and More refer to socio-economic barriers faced by the school's students.",
    "equity-band": "Bands run from Fewest to Most socio-economic barriers faced by the school's students.",
}
MAX_AGE_DAYS = 640  # a calendar year came out the next September

Series = dict[str, dict[str, dict[int, object]]]  # measure -> label -> year -> cell


def series(table: Grid, split: bool) -> Series:
    years = columns_by_year(table)
    found: Series = {name: {} for name in MEASURES}
    for labels, values in table.rows:
        measure = next((name for name, (heading, _) in MEASURES.items() if not split or heading == labels[0]), None)
        if measure:
            if labels[-1] in found[measure]:
                raise SkillError(6, f"source schema changed: {labels[-1]!r} appears twice")
            found[measure][labels[-1]] = {year: values.get(column) for year, column in years.items()}
    return found


def read(book: Workbook) -> dict[str, Series]:
    out = {}
    for kind, sheet in {"region": "5. Regional Council", **GROUPS}.items():
        out[kind] = series(grid(sheet_rows(book, sheet), YEAR, sheet, labels=2), split=True)
    parts = {"rate": "6a. Territorial Authority (AS)", "cases": "6b. Territorial Authority(Case)"}
    out["district"] = {}
    for measure, sheet in parts.items():
        title = " ".join(str(value) for number_, row in sheet_rows(book, sheet) if number_ < 8 for value in row.values())
        if MEASURES[measure][0] not in title:
            raise SkillError(6, f"source schema changed: sheet {sheet!r} is not headed {MEASURES[measure][0]!r}")
        out["district"][measure] = series(grid(sheet_rows(book, sheet), YEAR, sheet, labels=1), split=False)["rate"]
    for kind, tables in out.items():
        for measure, rows in tables.items():
            if "Total" not in rows:
                raise SkillError(6, f"source schema changed: no Total for {kind} {measure}")
    return out


def records(args: argparse.Namespace, meta: dict[str, Any], tables: Series, labels: list[str], describe: Any) -> list[dict[str, Any]]:
    span = {year: year for year in next(iter(tables["cases"].values()))}
    dated(meta, date(max(span), 12, 31), MAX_AGE_DAYS, "calendar year")
    out = []
    for label in labels:
        for measure in MEASURES if args.measure == "both" else [args.measure]:
            for year in pick_years(args.year, span):
                row = tables[measure].get(label)
                value, note = number(row.get(year)) if row else (None, "no rate is published for this row; not a zero")
                out.append({**describe(label), "year": year, "value": value, "unit": MEASURES[measure][1], "note": note})
    return limited(out, args.limit, meta)


def cmd_area(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    kind = "district" if args.district is not None else "region"
    asked = args.district if args.district is not None else args.region
    data = open_workbook(TABLE, meta, read)[kind]
    names = [name for name in data["cases"] if name != "Total"]

    def describe(label: str) -> dict[str, Any]:
        return {"area": "New Zealand", "area_type": "national"} if label == "Total" else {"area": label, "area_type": kind}

    if asked is None or fold(asked) in ("new zealand", "nz", "national", "total"):
        return records(args, meta, data, ["Total"], describe)
    meta["basis"] += " The area is where the school is, not where the student lives."
    if kind == "district" and fold(asked) in ("auckland", "auckland city"):
        raise SkillError(2, "districts split Auckland into local boards; use --region Auckland for all of Auckland, or name a board")
    chosen = names if asked == "all" else [match_place(asked, names, kind, {"Chatham Islands": "Area Outside Region"} if kind == "region" else {})]
    return records(args, meta, data, chosen, describe)


def cmd_breakdown(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)[args.by]
    if args.by in NOTES:
        meta["basis"] += " " + NOTES[args.by]
    names = list(data["cases"])
    chosen = names if args.group is None else [match_name(args.group, names, args.by, aliases={"Maori": "Māori", "European": "NZ European/Pākehā", "Pākehā": "NZ European/Pākehā"})]
    return records(args, meta, data, chosen, lambda label: {"area": "New Zealand", args.by.replace("-", "_"): label})


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Stand-downs from New Zealand schools", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--measure", choices=(*MEASURES, "both"), default="both", help="rate per 1,000 students, cases, or both (default)")
        command.add_argument("--year", help="latest (default), all, 2019 or 2015-2025")
        command.add_argument("--limit", type=positive_int, default=250, help="most rows to return (default 250)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    place = add("area", cmd_area, "New Zealand (default), a region, or a district").add_mutually_exclusive_group()
    place.add_argument("--region", help="region, or all")
    place.add_argument("--district", help="district, city or Auckland local board, or all")
    breakdown = add("breakdown", cmd_breakdown, "national stand-downs by one characteristic")
    breakdown.add_argument("--by", choices=tuple(GROUPS), required=True)
    breakdown.add_argument("--group", help="one group, for example --by ethnicity --group Māori")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
