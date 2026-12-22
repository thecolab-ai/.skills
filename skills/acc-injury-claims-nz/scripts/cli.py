#!/usr/bin/env python3
"""ACC injury claims and costs from ACC's yearly workbooks on data.govt.nz."""
from __future__ import annotations

import argparse
import re
from dataclasses import replace
from datetime import date
from typing import Any

import accdata as source
from support import ArgumentParser, SkillError, limit_rows, match_name, positive_int, run

BASE_META = {
    "source_url": source.DATASET_ROOT + "acc-general-claims-data-update",
    "publisher": "Accident Compensation Corporation (ACC)",
    "note": "New claims are claims lodged in the year. Active claims are claims ACC paid something on in the year, so they include older injuries.",
}
DIMENSION_NAMES = tuple(sorted(set(source.DIMENSIONS.values())))
REGION_COST_ERROR = (
    "These ACC cost tables split across regions are left out: their region headings do not match ACC's own yearly region costs, "
    "so the dollars sit under the wrong region. Use costs --by region (without --across), which reads the yearly table."
)


def current_date() -> date:
    return date.today()


def choose_table(tables: list[source.Table], measure: str, by: str, across: str, number: int | None) -> source.Table:
    if number is not None:
        found = [table for table in tables if table.number == number]
        if not found:
            raise SkillError(2, f"no table {number}; run the tables command to list them")
    else:
        found = [table for table in tables if (table.measure, table.by, table.across) == (measure, by, across)]
    if not found:
        pairs = sorted({f"--by {t.by} --across {t.across}" for t in tables if t.measure == measure and not t.problem})
        raise SkillError(2, f"ACC does not publish {measure} by {by} across {across} for this topic. Available: {'; '.join(pairs)}")
    if len(found) > 1:
        raise SkillError(2, f"more than one table fits; add --table with one of: {', '.join(str(t.number) for t in found)}")
    if found[0].measure != measure:
        raise SkillError(2, f"table {number} holds {found[0].measure}, not {measure}")
    if found[0].problem:
        raise SkillError(7, REGION_COST_ERROR)
    return found[0]


def cell_record(table: source.Table, topic: str, label: str, column: int, value: object) -> dict[str, Any]:
    record: dict[str, Any] = {"topic": topic, "measure": table.measure}
    if table.across == "year":
        record["financial_year"] = table.columns[column]
    else:
        record["period"] = source.period_of(table)[0]
    record[table.by.replace("-", "_")] = label
    if table.across != "year":
        # Two dimensions can share a name only if ACC repeats one; keep both visible.
        record[table.across.replace("-", "_")] = table.columns[column]
    if isinstance(value, (int, float)):
        record["value"] = round(value, 2) if table.measure == "active claim costs" else value
        record["status"] = "published"
    elif value is None:
        record["value"] = None
        record["status"] = "blank in the source; not a zero"
    else:
        record["value"] = None
        record["status"] = f"suppressed by ACC ({value})"
    record["unit"] = source.MEASURES[table.measure]
    return record


def pick_years(table: source.Table, wanted: str | None, default_all: bool) -> list[int]:
    columns = sorted(table.columns, key=lambda column: table.columns[column])
    if wanted == "all" or (wanted is None and default_all):
        return columns
    if wanted is None or wanted == "latest":
        return columns[-1:]
    match = [column for column in columns if table.columns[column] == wanted]
    if not match:
        raise SkillError(2, f"no year {wanted!r}; years run from {table.columns[columns[0]]} to {table.columns[columns[-1]]}")
    return match


def yearly_totals(tables: list[source.Table], topic: str, measure: str, year: str | None) -> list[dict[str, Any]]:
    """Add up a yearly table whose rows count each claim once: gender, or age for a year where gender has hidden cells."""
    options = [t for by in ("gender", "age") for t in tables if (t.measure, t.by, t.across) == (measure, by, "year")]

    def gaps(choice: tuple[source.Table, int]) -> int:
        table, column = choice
        return sum(not isinstance(values.get(column), (int, float)) for _, values in table.rows)

    # ACC can hide a cell in one table one year and in the other table the next, so choose for each year.
    # Either table can also lack a year, so offer the years of both.
    years = replace(options[0], columns=dict(enumerate(sorted({name for table in options for name in table.columns.values()}))))
    records = []
    for name in [years.columns[column] for column in pick_years(years, year, True)]:
        table, column = min(((t, c) for t in options for c, label in t.columns.items() if label == name), key=gaps)
        values = [values.get(column) for _, values in table.rows]
        numbers = [value for value in values if isinstance(value, (int, float))]
        record = cell_record(table, topic, "all", column, sum(numbers))
        del record[table.by]
        record["worked_out_from"] = f"sum of ACC table {table.number} (by {table.by})"
        if len(numbers) != len(values):
            record["value"] = None
            record["at_least"] = round(sum(numbers), 2)
            record["status"] = f"unknown: ACC hides or leaves blank {len(values) - len(numbers)} part(s) of this total"
        records.append(record)
    return records


def answer(args: argparse.Namespace, meta: dict[str, Any], measure: str) -> list[dict[str, Any]]:
    # Refuse before fetching: the answer does not depend on the file.
    if (args.topic, measure, args.across) == source.MISLABELLED:
        raise SkillError(7, REGION_COST_ERROR)
    if args.by is None and args.table is None:
        if args.row or args.column or args.across != "year":
            raise SkillError(2, "--row, --column and --across need --by")
        tables = source.load(args.topic, current_date(), meta)
        return limit_rows(yearly_totals(tables, args.topic, measure, args.year), args.limit, meta)
    tables = source.load(args.topic, current_date(), meta)
    table = choose_table(tables, measure, args.by, args.across, args.table)
    meta["table"] = f"Table {table.number}: {table.title}"
    rows = table.rows
    if args.row:
        name = match_name(args.row, [label for label, _ in rows], table.by)
        rows = [row for row in rows if row[0] == name]
    if table.across == "year":
        if args.column:
            raise SkillError(2, "use --year to pick a year")
        columns = pick_years(table, args.year, bool(args.row))
    else:
        if args.year:
            raise SkillError(2, f"this table covers one period only: {source.period_of(table)[0]}")
        columns = sorted(table.columns)
        if args.column:
            name = match_name(args.column, table.columns.values(), table.across)
            columns = [column for column in columns if table.columns[column] == name]
    if "ethnicity" in (table.by, table.across):
        meta["ethnicity_basis"] = "people with more than one ethnicity are counted once in each, so rows add to more than the total"
    records = [cell_record(table, args.topic, label, column, values.get(column)) for label, values in rows for column in columns]
    return limit_rows(records, args.limit, meta)


def cmd_datasets(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    records = source.list_datasets()
    meta["source_url"] = source.API_ROOT + "package_search"
    meta["latest_data"] = max(record["file_updated"] for record in records)
    return records


def cmd_tables(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "table": table.number,
            "measure": table.measure,
            "by": table.by,
            "across": table.across,
            "rows": len(table.rows),
            "available": "no: ACC's region headings are wrong" if table.problem else "yes",
            "title": table.title,
        }
        for table in source.load(args.topic, current_date(), meta)
    ]


def cmd_claims(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    return answer(args, meta, f"{args.measure} claims")


def cmd_costs(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    return answer(args, meta, "active claim costs")


def cmd_sport(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    tables = source.load("sport", current_date(), meta)
    records = []
    for measure in source.MEASURES:
        table = choose_table(tables, measure, "sport", "year", None)
        name = match_name(args.name, [label for label, _ in table.rows], "sport")
        values = dict(table.rows)[name]
        records += [cell_record(table, "sport", name, column, values.get(column)) for column in pick_years(table, args.year, True)]
    return records


def year(value: str) -> str:
    if not re.fullmatch(r"20\d\d/\d\d|all|latest", value):
        raise argparse.ArgumentTypeError("must be a financial year such as 2025/26, or all, or latest")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="ACC injury claims and costs")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    def add_query(command: argparse.ArgumentParser) -> None:
        command.add_argument("--topic", choices=tuple(source.TOPICS), default="general", help="which ACC workbook (default general: all injuries)")
        command.add_argument("--by", choices=DIMENSION_NAMES, help="split into rows; leave out for yearly totals")
        command.add_argument("--across", choices=DIMENSION_NAMES, default="year", help="second split (default year)")
        command.add_argument("--row", help="keep one row, for example --by cause --row puncture")
        command.add_argument("--column", help="keep one column of the second split")
        command.add_argument("--year", type=year, help="2025/26, all or latest")
        command.add_argument("--table", type=positive_int, help="use one table number from the tables command")
        command.add_argument("--limit", type=positive_int, default=100, help="most rows to return (default 100)")

    add("datasets", cmd_datasets, "ACC's six yearly workbooks, their dates and licences")
    tables = add("tables", cmd_tables, "tables inside one workbook")
    tables.add_argument("--topic", choices=tuple(source.TOPICS), default="general", help="which ACC workbook")
    claims = add("claims", cmd_claims, "number of claims")
    claims.add_argument("--measure", choices=("new", "active"), default="new", help="new: lodged in the year; active: paid on in the year")
    add_query(claims)
    add_query(add("costs", cmd_costs, "what ACC paid on active claims"))
    sport = add("sport", cmd_sport, "new claims, active claims and costs for one sport")
    sport.add_argument("name", help="sport, for example netball")
    sport.add_argument("--year", type=year, help="2025/26, all or latest (default all)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, BASE_META)


if __name__ == "__main__":
    raise SystemExit(main())
