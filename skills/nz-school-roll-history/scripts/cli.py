#!/usr/bin/env python3
"""Students and schools on 1 July each year, from two Ministry of Education time-series workbooks."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, Grid, SkillError, Table, columns_by_year, dated, fold, grid, limited, match_name, match_place, number,
    open_workbook, pick_years, positive_int, run, sheet_rows, warn,
)
from workbook import Workbook

TABLES = {
    "students": Table(
        query="student roll by territorial authority",
        title=r"Schooling - Student roll by territorial authority \d{4}-\d{4}",
        provider="Ministry of Education",
        slug="j7qQUtTShcAw5N5R",
    ),
    "schools": Table(
        query="number of schools by territorial authority",
        title=r"Schooling - Number of schools by territorial authority \d{4}-\d{4}",
        provider="Ministry of Education",
        slug="vLrLdebD46LV8Sdz",
    ),
}
SOURCE_URL = ROOT + "table/" + TABLES["students"].slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = "Counts on 1 July each year."
SHEETS = {
    "students": {
        "region": "Regional Council", "district": "Territorial Authority - Board", "year-level": "Year Level", "age": "Age",
        "ethnicity": "Ethnic Group Total Response", "gender": "Student Gender", "sector": "Sector", "school-type": "School Type",
        "authority": "Authority", "school-gender": "School Gender", "urban-rural": "Urban Rural", "equity-band": "EQI Group and Band",
    },
    "schools": {
        "region": "Regional Council", "district": "Territorial Authority", "sector": "Sector", "school-type": "Type", "authority": "Authority",
        "school-gender": "School Gender", "urban-rural": "UrbanRural", "equity-band": "EQI Band",
    },
}
GROUPS = tuple(name for name in SHEETS["students"] if name not in ("region", "district"))
NOTES = {
    "ethnicity": "A student is counted in every ethnic group they belong to, so groups add to more than the roll, and there is no Total row. "
                 "Before 2012 MELAA students were in Other. Before 2019 the ethnicity of international students was not always collected.",
    "gender": "Another Gender / Not Stated has been recorded only in recent years and is still settling.",
    "equity-band": "Bands run from Fewest to Most socio-economic barriers faced by the school's students.",
}
MAX_AGE_DAYS = 540  # July counts came out in November

Tables = dict[str, dict[str, dict[int, object]]]


def reader(count: str) -> Any:
    def read(book: Workbook) -> Tables:
        out: Tables = {}
        for kind, sheet in SHEETS[count].items():
            table: Grid = grid(sheet_rows(book, sheet), YEAR, sheet, labels=2 if (count, kind) == ("students", "equity-band") else 1)
            years = columns_by_year(table)
            rows: dict[str, dict[int, object]] = {}
            for labels, values in table.rows:
                name = re.sub(r"(?<=[A-Za-z])\d$", "", labels[-1])  # a footnote mark, as in MELAA1
                if name in rows:
                    raise SkillError(6, f"source schema changed: {name!r} appears twice in sheet {sheet!r}")
                if values:
                    rows[name] = {year: values.get(column) for year, column in years.items()}
            if kind != "ethnicity" and "Total" not in rows:
                raise SkillError(6, f"source schema changed: sheet {sheet!r} has no Total")
            out[kind] = rows
        return out

    return read


def blank_note(rows: dict[str, dict[int, object]], year: int) -> str | None:
    """Why a blank means none: every other row in the sheet adds up to its Total. None when that can't be shown."""
    total = rows.get("Total", {}).get(year)
    parts = [cells.get(year) for name, cells in rows.items() if name not in ("Total", "Total Auckland")]
    if total is None or not all(part is None or isinstance(part, int) for part in parts) or sum(part or 0 for part in parts) != total:  # type: ignore[misc]
        return None
    return "left blank by the source; the other rows add up to the Total, so none were counted"


def collect(args: argparse.Namespace, meta: dict[str, Any], kind: str, choose: Any, describe: Any) -> list[dict[str, Any]]:
    """Rows for students, schools or both. Each count has its own table, address and years."""
    wanted = ["students", "schools"] if args.count == "both" else [args.count]
    if kind not in SHEETS["schools"]:
        if args.count == "schools":
            raise SkillError(2, f"the source counts only students by {kind}, not schools")
        wanted = ["students"]
    out: list[dict[str, Any]] = []
    latest: list[date] = []
    failures: list[SkillError] = []
    misses: list[tuple[str, SkillError]] = []  # a name or year that only the other table has
    for count in wanted:
        part: dict[str, Any] = {}
        try:
            book = open_workbook(TABLES[count], part, reader(count))
        except SkillError as exc:
            failures.append(exc)
            warn(meta, f"PARTIAL: no {count} here, because their table could not be read ({exc}).")
            continue
        rows = book[kind]
        years = {year: year for year in next(iter(rows.values()))}
        try:
            labels, picked = choose(list(rows)), pick_years(args.year, years)
        except SkillError as exc:
            misses.append((count, exc))
            continue
        for message in part.pop("warnings", []):
            warn(meta, f"{count}: {message}")
        prefix = f"{count}_" if latest else ""  # the second table's details stand beside the first's
        meta.update({prefix + key: value for key, value in part.items()})
        latest.append(date(max(years), 7, 1))
        for label in labels:
            for year in picked:
                value, note = number(rows[label].get(year))
                if note and rows[label].get(year) is None:
                    note = blank_note(rows, year) or note
                out.append({**describe(label), "date": f"{year}-07-01", "value": value, "unit": count, "note": note})
        if kind == "ethnicity":
            for year in picked:
                groups, roll = sum(cells.get(year) or 0 for cells in rows.values() if isinstance(cells.get(year), int)), book["region"]["Total"].get(year)  # type: ignore[misc]
                if isinstance(roll, int) and groups < roll:
                    warn(meta, f"INCOMPLETE: in {year} the ethnic groups add to {groups:,}, fewer than the roll of {roll:,}, so the source missed some students. Don't compare {year} with other years.")
    if not latest:
        raise failures[0] if failures else misses[0][1]
    for count, exc in misses:
        warn(meta, f"PARTIAL: no {count} here ({exc}).")
    dated(meta, min(latest), MAX_AGE_DAYS, "July count")
    return limited(out, args.limit, meta)


def cmd_area(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    kind = "district" if args.district is not None else "region"
    asked = args.district if args.district is not None else args.region
    if asked is not None and args.count != "schools":
        meta["basis"] += " Students are counted where their school is, not where they live."
    if kind == "district" and asked == "all":
        meta["basis"] += " 'Auckland (all local boards)' already includes each Auckland local board, so don't add both."
    if asked is not None:
        meta["basis"] += " 'Not Applicable' covers schools with no fixed area, mainly the Correspondence School."

    def choose(names: list[str]) -> list[str]:
        if asked is None or fold(asked) in ("new zealand", "nz", "national", "total"):
            return ["Total"]
        places = [name for name in names if name != "Total"]
        if asked == "all":
            return places
        aliases = {"Auckland": "Total Auckland", "Auckland City": "Total Auckland"} if kind == "district" else {"Chatham Islands": "Chatham Is. County"}
        return [match_place(asked, places, kind, aliases)]

    def describe(label: str) -> dict[str, Any]:
        if label == "Total":
            return {"area": "New Zealand", "area_type": "national"}
        board = label.startswith("Auckland-")
        name = "Auckland (all local boards)" if label == "Total Auckland" else re.sub(r"^Auckland-\s*", "", label)
        return {"area": name, "area_type": "Auckland local board" if board else kind}

    return collect(args, meta, kind, choose, describe)


def cmd_breakdown(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    if args.by in NOTES:
        meta["basis"] += " " + NOTES[args.by]
    aliases = {"Private": "Private: Fully Reg.", "European": "European\\Pākehā", "Pākehā": "European\\Pākehā", "Integrated": "State: Integrated", "State-integrated": "State: Integrated", "Charter": "Charter School"}

    def choose(names: list[str]) -> list[str]:
        return names if args.group is None else [match_name(args.group, names, args.by, aliases=aliases)]

    return collect(args, meta, args.by, choose, lambda label: {"area": "New Zealand", args.by.replace("-", "_"): label.replace("\\", "/")})


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Students and schools in New Zealand on 1 July each year", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--count", choices=("students", "schools", "both"), default="both", help="what to count (default both)")
        command.add_argument("--year", help="latest (default), all, 2019 or 2015-2026")
        command.add_argument("--limit", type=positive_int, default=250, help="most rows to return (default 250)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    place = add("area", cmd_area, "New Zealand (default), a region, or a district").add_mutually_exclusive_group()
    place.add_argument("--region", help="region, or all")
    place.add_argument("--district", help="district, city or Auckland local board, or all")
    breakdown = add("breakdown", cmd_breakdown, "national counts by one characteristic")
    breakdown.add_argument("--by", choices=GROUPS, required=True)
    breakdown.add_argument("--group", help="one group, for example --by year-level --group 'Year 1'")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
