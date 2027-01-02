#!/usr/bin/env python3
"""Legal aid grants and spending, from the Ministry of Justice's yearly workbook."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, ArgumentParser, Grid, SkillError, Table, columns_by_year, dated, grid, limited, match_name, match_place, number,
    open_workbook, pick_years, positive_int, run, sheet_rows, text,
)
from workbook import Workbook

GRANTS = Table(
    query="legal aid grants by region",
    title=r"Justice - Legal Aid grants, by region \d{4}-\d{4}",
    provider="Ministry of Justice",
    slug="ExQyzzwnd1vXSSio",
)
SPENDING = Table(
    query="legal aid grants expenditure",
    title=r"Justice - Legal Aid grants expenditure, by legal aid type \d{4}-\d{4}",
    provider="Ministry of Justice",
    slug="w87oS0uSxU3s3oJC",
)
SOURCE_URL = ROOT + "table/" + GRANTS.slug
PUBLISHER = "Ministry of Justice, republished by Figure.NZ"
BASIS = "Grants of legal aid in years ended 30 June. One person can have several grants. Criminal figures exclude the Public Defence Service."
SHEETS = {"national": "1.Total grants and expenditure", "region": "2.Grants by region", "gender": "3.Grants by applicant gender", "age": "4.Grants by applicant age"}
TYPES = {"criminal": "Criminal", "family": "Family", "civil": "Civil", "waitangi": "Waitangi Tribunal", "total": "Total"}
FINANCIAL_YEAR = re.compile(r"\d{4}/\d{4}")
MAX_AGE_DAYS = 460  # a June year came out in mid-September

Data = dict[str, dict[str, Grid]]


def read(book: Workbook) -> Data:
    """sheet kind -> legal aid type (or 'grants'/'spending' nationally) -> table."""
    found: Data = {}
    for kind, sheet in SHEETS.items():
        stacks: list[tuple[str, list[tuple[int, dict[int, object]]]]] = []
        for row in sheet_rows(book, sheet):
            title = text(row[1].get(1))
            if re.match(r"Table \d+[a-z]:", title):
                stacks.append((title, []))
            if stacks:
                stacks[-1][1].append(row)
        found[kind] = {}
        for title, rows in stacks:
            if kind == "national":
                key = "spending" if "expenditure" in title.lower() else "grants"
            else:
                hits = [name for name in TYPES.values() if f" {name.lower()} " in title.lower()]
                if len(hits) != 1:
                    raise SkillError(6, f"source schema changed: cannot tell the type of legal aid in {title!r}")
                key = hits[0]
            table = grid(iter(rows), FINANCIAL_YEAR, title, labels=1)
            if key in found[kind] or "Total" not in {labels[0] for labels, _ in table.rows}:
                raise SkillError(6, f"source schema changed: {title!r} is repeated or has no Total")
            found[kind][key] = table
        wanted = {"grants", "spending"} if kind == "national" else set(TYPES.values()) - {"Total"}
        if set(found[kind]) != wanted:
            raise SkillError(6, f"source schema changed: sheet {sheet!r} lacks {sorted(wanted - set(found[kind]))}")
    return found


def cells(args: argparse.Namespace, meta: dict[str, Any], table: Grid, label: str, unit: str, extra: dict[str, Any]) -> list[dict[str, Any]]:
    years = columns_by_year(table, lambda heading: int(heading[-4:]))
    if "latest_data" not in meta:
        dated(meta, date(max(years), 6, 30), MAX_AGE_DAYS, "June year")
    values = next(row for labels, row in table.rows if labels[0] == label)
    out = []
    for column in pick_years(args.year, years, financial=True):
        value, note = number(values.get(column), {"-": "no information exists"})
        out.append({**extra, "year_ended_june": int(table.columns[column][-4:]), "value": value, "unit": unit, "note": note})
    return out


def kinds(args: argparse.Namespace) -> list[str]:
    return list(TYPES.values()) if args.type == "all" else [TYPES[args.type]]


def cmd_grants(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    if args.region and args.type == "total":
        raise SkillError(2, "the Ministry publishes no regional total across types; use --type all")
    data = open_workbook(GRANTS, meta, read)
    out: list[dict[str, Any]] = []
    if not args.region or args.region.lower() in ("new zealand", "nz", "national"):
        for kind in kinds(args):
            out += cells(args, meta, data["national"]["grants"], kind, "grants", {"area": "New Zealand", "legal_aid_type": kind})
        return limited(out, args.limit, meta)
    meta["basis"] += " A region is where the lawyer is based, not where the applicant lives. 'No Region' means none was recorded."
    names = [labels[0] for labels, _ in data["region"]["Criminal"].rows if labels[0] != "Total"]
    chosen = names if args.region == "all" else [match_place(args.region, names, "region", {"Unknown": "No Region"})]
    for name in chosen:
        for kind in kinds(args):
            if kind != "Total":
                out += cells(args, meta, data["region"][kind], name, "grants", {"area": name, "legal_aid_type": kind})
    return limited(out, args.limit, meta)


def cmd_spending(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(SPENDING, meta, read)
    meta["basis"] = (
        "Spending on legal aid grants in years ended 30 June, New Zealand only. Excludes the Duty Lawyer service, Police Detention Legal "
        "Assistance, the Family Legal Advice Service and the Public Defence Service. The source does not say whether GST is included."
    )
    out: list[dict[str, Any]] = []
    for kind in kinds(args):
        out += cells(args, meta, data["national"]["spending"], kind, "NZD", {"area": "New Zealand", "legal_aid_type": kind})
    return limited(out, args.limit, meta)


def cmd_breakdown(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(GRANTS, meta, read)[args.by]
    if args.by == "gender":
        meta["basis"] += " Application forms stopped asking for gender in late 2017, so many later grants are Unknown."
    names = [labels[0] for labels, _ in data["Criminal"].rows]
    chosen = [match_name(args.group, names, args.by)] if args.group else names
    out: list[dict[str, Any]] = []
    for kind in kinds(args):
        if kind != "Total":
            for name in chosen:
                out += cells(args, meta, data[kind], name, "grants", {"area": "New Zealand", "legal_aid_type": kind, args.by: name})
    return limited(out, args.limit, meta)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="New Zealand legal aid grants and spending", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str, types: tuple[str, ...]) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--type", choices=types, default="all", help="type of legal aid (default all, shown separately)")
        command.add_argument("--year", help="year ended June: latest (default), all, 2025 (same as 2024/25) or 2016-2025")
        command.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    each = (*TYPES, "all")
    add("grants", cmd_grants, "number of grants, for New Zealand or a region", each).add_argument("--region", help="region where the lawyer is based, or all")
    add("spending", cmd_spending, "national spending on grants", each)
    breakdown = add("breakdown", cmd_breakdown, "national grants by the applicant's age or gender", tuple(name for name in each if name != "total"))
    breakdown.add_argument("--by", choices=("age", "gender"), required=True)
    breakdown.add_argument("--group", help="one group, for example --by age --group '19 to 29'")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
