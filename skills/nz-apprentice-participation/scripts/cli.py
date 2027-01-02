#!/usr/bin/env python3
"""Apprentices by place of work and field of study, from the Ministry of Education's workplace-based learning workbook."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, SkillError, Table, dated, fold, limited, match_name, match_place, number, open_workbook, pick_years,
    positive_int, run, sheet_rows, text, warn,
)
from workbook import Workbook

TABLE = Table(
    query="apprentices by region",
    title=r"Education - Apprentices by region \d{4}-\d{4}",
    provider="Ministry of Education",
    slug="EtCpz2JJEjiPv47V",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = (
    "People taking part in an apprenticeship during the calendar year. Counts are rounded to the nearest 5, so 0 can mean one or two people. "
    "Someone counts once in every place or field they were in and once in the total, so don't add places or fields."
)
PLACES, FIELDS, FIELDS_BY_REGION = "ITP.13", "ITP.15", "ITP.16"
LEVELS = ("broad", "narrow", "detailed")
MAX_AGE_DAYS = 580  # a calendar year came out the next May

Section = dict[str, dict[Any, object]]


def sections(book: Workbook, sheet: str, head_row: int, starts: dict[str, str]) -> tuple[str, dict[int, str], dict[str, Section], dict[int, str]]:
    """Title, headings, and tables: a line of its own names each table, and its rows run to the next gap."""
    lines = {line: cells for line, cells in sheet_rows(book, sheet)}
    title = text(lines.get(1, {}).get(2))
    heads = {column: text(value) for column, value in lines.get(head_row, {}).items() if column > 2 and text(value)}
    above = {column: text(value) for column, value in lines.get(head_row - 1, {}).items() if column > 2 and text(value)}
    if not heads:
        raise SkillError(6, f"source schema changed: sheet {sheet!r} has no headings in row {head_row}")
    found: dict[str, Section] = {}
    current: Section | None = None
    for line in range(head_row + 1, max(lines) + 1):
        cells = lines.get(line, {})
        label = text(cells.get(2))
        if not label or text(cells.get(1)):  # a gap, or a numbered note
            current = None
        elif not any(column in cells for column in heads):
            key = next((name for name, words in starts.items() if label.lower().startswith(words)), None)
            current = found.setdefault(key, {}) if key else None
        elif current is not None:
            if label in current:
                raise SkillError(6, f"source schema changed: {label!r} appears twice in sheet {sheet!r}")
            current[label] = {column: cells.get(column) for column in heads}
    if set(found) != set(starts) or any("Total" not in rows for name, rows in found.items() if sheet != FIELDS_BY_REGION):
        raise SkillError(6, f"source schema changed: sheet {sheet!r} lacks a table or its total; found {sorted(found)}")
    return title, heads, found, above


def read(book: Workbook) -> dict[str, Any]:
    _, heads, found, above = sections(book, PLACES, 4, {"region": "location of employment - regional", "district": "location of employment - territorial"})
    kinds: dict[int, str] = {}
    for column in sorted(heads):
        over = above.get(column, "").lower()
        kinds[column] = "all" if over.startswith("all apprentices") else "nz" if over.startswith("new zealand apprentices") else kinds.get(column - 1, "")
    if not all(YEAR.fullmatch(head) for head in heads.values()) or set(kinds.values()) != {"all", "nz"}:
        raise SkillError(6, f"source schema changed: sheet {PLACES!r} is headed {sorted(set(above.values()))}")
    places = {
        kind: {label: {(kinds[column], int(head)): cells[column] for column, head in heads.items()} for label, cells in rows.items()}
        for kind, rows in found.items()
    }
    starts = {level: f"{level} field of study" for level in LEVELS}
    title, heads, found, _ = sections(book, FIELDS, 3, starts)
    if not title.lower().startswith("apprentices by field of study") or not all(YEAR.fullmatch(head) for head in heads.values()):
        raise SkillError(6, f"source schema changed: sheet {FIELDS!r} is titled {title!r}")
    fields = {level: {label: {int(head): cells[column] for column, head in heads.items()} for label, cells in rows.items()} for level, rows in found.items()}
    title, heads, found, _ = sections(book, FIELDS_BY_REGION, 4, starts)
    year = re.search(r"apprentices by .* in (\d{4})$", title, re.I)
    if not year or "Total" not in heads.values():
        raise SkillError(6, f"source schema changed: sheet {FIELDS_BY_REGION!r} is titled {title!r}")
    regional = {level: {label: {head: cells[column] for column, head in heads.items()} for label, cells in rows.items()} for level, rows in found.items()}
    return {"places": places, "fields": fields, "regional": regional, "regional_year": int(year[1])}


def explain_auckland(data: dict[str, Any], meta: dict[str, Any], year: int) -> None:
    """The regional and district tables cover the same Auckland, but the source gives very different counts."""
    regions, districts = data["places"]["region"], data["places"]["district"]
    region, district, total = (rows.get(name, {}).get(("all", year)) for rows, name in ((regions, "Auckland"), (districts, "Auckland"), (regions, "Total")))
    known = [cells.get(("all", year)) for name, cells in regions.items() if name != "Total"]
    if not all(isinstance(value, (int, float)) for value in (region, district, total, *known)) or abs(district - region) <= 0.02 * district:
        return
    message = f"The source contradicts itself on Auckland in {year}: {region:,} apprentices in its regional table, {district:,} in its district table."
    if sum(known) < total and district > region:
        message += f" Its regions add up to {total - sum(known):,} fewer than New Zealand's {total:,}, so the regional figure looks too low. Quote both."
    warn(meta, message)


def cmd_area(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    kind = "district" if args.district is not None else "region"
    asked = args.district if args.district is not None else args.region
    rows = data["places"][kind]
    years = {year: year for _, year in next(iter(rows.values()))}
    dated(meta, date(max(years), 12, 31), MAX_AGE_DAYS, "calendar year")
    names = [name for name in rows if name != "Total"]
    if asked is None or fold(asked) in ("new zealand", "nz", "national", "total"):
        chosen = ["Total"]
    else:
        meta["basis"] += " The area is where the apprentice works."
        chosen = names if asked == "all" else [match_place(asked, names, kind, {})]
    picked = pick_years(args.year, years)
    if "Auckland" in chosen:
        explain_auckland(data, meta, max(picked))
    out = []
    for name in chosen:
        for year in picked:
            everyone, first = number(rows[name].get(("all", year)))
            nz, second = number(rows[name].get(("nz", year)))
            place = {"area": "New Zealand", "area_type": "national"} if name == "Total" else {"area": name, "area_type": kind}
            out.append({**place, "year": year, "value": everyone, "of_which_new_zealand_apprentices": nz, "unit": "apprentices", "note": first or second})
    return limited(out, args.limit, meta)


def cmd_fields(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    latest = max(next(iter(data["fields"]["broad"].values())))
    dated(meta, date(latest, 12, 31), MAX_AGE_DAYS, "calendar year")
    tables = data["fields"]
    if args.region is not None:
        tables, year = data["regional"], data["regional_year"]
        if pick_years(args.year, {known: known for known in next(iter(data["fields"]["broad"].values()))}) != [year]:
            raise SkillError(2, f"the source gives fields by region for {year} only; leave out --region for other years")
        meta["basis"] += " The region is where the apprentice works."
    levels = [args.level] if args.level else ["broad"] if args.field is None else list(LEVELS)
    picks: list[tuple[str, str]] = []
    if args.field is None:
        picks = [(level, name) for level in levels for name in tables[level]]
    else:
        # Broadest level holding the field, so that Building is the narrow field and not one trade within it.
        for level in levels:
            try:
                picks = [(level, match_name(args.field, tables[level], "field", first_words=False))]
                break
            except SkillError:
                continue
        if not picks:
            key = fold(args.field)
            near = [f"{name} ({level})" for level in levels for name in tables[level] if key in fold(name)]
            listed = near or [name for name in tables[levels[0]] if name != "Total"]
            raise SkillError(2, f"unknown field {args.field!r}. {'Similar' if near else 'Choose from, or see --level narrow or detailed'}: {'; '.join(listed[:25])}")
    out = []
    if args.region is not None:
        names = [name for name in next(iter(tables["broad"].values())) if name != "Total"]
        areas = names if args.region == "all" else [match_place(args.region, names, "region", {})]
        if "Auckland" in areas:
            explain_auckland(data, meta, year)
        cells = [(area, year, level, name, tables[level][name].get(area)) for area in areas for level, name in picks]
    else:
        years = pick_years(args.year, {known: known for known in next(iter(tables["broad"].values()))})
        cells = [("New Zealand", year, level, name, tables[level][name].get(year)) for level, name in picks for year in years]
    for area, year, level, name, cell in cells:
        value, note = number(cell)
        out.append({"area": area, "field": name, "field_level": level, "year": year, "value": value, "unit": "apprentices", "note": note})
    return limited(out, args.limit, meta)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Apprentices in New Zealand by place of work and field of study", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--year", help="latest (default), all, 2019 or 2016-2025")
        command.add_argument("--limit", type=positive_int, default=250, help="most rows to return (default 250)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    place = add("area", cmd_area, "apprentices in New Zealand (default), a region, or a district").add_mutually_exclusive_group()
    place.add_argument("--region", help="region of employment, or all")
    place.add_argument("--district", help="district or city of employment, or all")
    fields = add("fields", cmd_fields, "apprentices by field of study")
    fields.add_argument("--field", help="one field, for example Building")
    fields.add_argument("--level", choices=LEVELS, help="how finely to split fields (default broad)")
    fields.add_argument("--region", help="region of employment, or all; newest year only")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
