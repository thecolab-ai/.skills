#!/usr/bin/env python3
"""Students completing tertiary qualifications by provider, level and field, from the Ministry of Education's workbook."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, Grid, SkillError, Table, dated, fold, grid, limited, match_name, number, open_workbook, pick_years, positive_int,
    run, sheet_rows, text, warn,
)
from workbook import Workbook

TABLE = Table(
    query="students completing qualifications by sub-sector provider",
    title=r"Tertiary Education - Domestic and international students completing qualifications by sub-sector, provider and qualification \d{4}",
    provider="Ministry of Education",
    slug="d2qpxVX8krxtbmvn",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = (
    "Students who completed a formal qualification in the calendar year. Counts are rounded to the nearest 5, so 0 can mean one or two people. "
    "Someone counts once in every provider, level or field they completed in and once in the total, so don't add rows."
)
LEVEL_HEADING = re.compile(r"(?:Certificates|Bachelors|Graduate|Honours|Masters|Doctorates)\b.*|Total")
NAMES, BY_YEAR, BY_ORIGIN, BY_FIELD = "COM.19", "COM.20", "COM.21", "COM.25"
SHEETS = {BY_YEAR: "Year", BY_ORIGIN: "Domestic or international", BY_FIELD: "Field of study"}
LEVELS = {
    "Bachelors": "Bachelors degrees 7", "Bachelor": "Bachelors degrees 7", "Bachelor's": "Bachelors degrees 7", "Degree": "Bachelors degrees 7",
    "Masters": "Masters 9", "Master's": "Masters 9", "Master": "Masters 9", "Doctorates": "Doctorates 10", "Doctorate": "Doctorates 10",
    "PhD": "Doctorates 10", "Honours": "Honours & postgrad. cert/dips. 8", "Postgraduate": "Honours & postgrad. cert/dips. 8",
}
SHORT = {
    "AUT": "Auckland University of Technology", "Victoria University": "Victoria University of Wellington", "VUW": "Victoria University of Wellington",
    "Massey": "Massey University", "Lincoln": "Lincoln University", "MIT": "Manukau Institute of Technology", "Ara": "Ara Institute of Canterbury",
    "EIT": "Eastern Institute of Technology", "UCOL": "Universal College of Learning (UCOL)", "SIT": "Southern Institute of Technology",
    "NMIT": "Nelson Marlborough Institute of Technology", "WITT": "Western Institute of Technology at Taranaki", "WelTec": "Wellington Institute of Technology",
    "Wintec": "Waikato Institute of Technology", "Toi Ohomai": "Toi Ohomai Institute of Technology", "Tai Poutini": "Tai Poutini Polytechnic",
    "Open Polytechnic": "The Open Polytechnic of New Zealand", "Unitec": "Manukau Institute of Technology and Unitec", "Whitireia": "Whitireia & WelTec",
}
# Rows named after two providers when one of the two also has a row of its own.
TWO_NAMES = {
    "Manukau Institute of Technology and Unitec": "Manukau Institute of Technology",
    "Whitireia & WelTec": "Wellington Institute of Technology",
}
SECTORS = {"universities": "Universities", "polytechnics": "Polytechnics", "wananga": "Wānanga", "public": "Public providers", "private": "Private training establishments"}
MAX_AGE_DAYS = 640  # a calendar year came out the next July

Rows = dict[tuple[str, str, str], dict[int, object]]


def read(book: Workbook) -> dict[str, Any]:
    out: dict[str, Any] = {"indicative": None}
    for sheet, third in SHEETS.items():
        lines = list(sheet_rows(book, sheet))
        found: Grid = grid(lines, LEVEL_HEADING, sheet, labels=3)
        if [fold(name) for name in found.headings] != ["subsector", "provider", fold(third)] or "Total" not in found.columns.values():
            raise SkillError(6, f"source schema changed: sheet {sheet!r} is headed {found.headings}")
        rows: Rows = {}
        for (sector, provider, split), cells in found.rows:
            key = (fold(sector), fold(provider), fold(split))
            if key in rows:
                raise SkillError(6, f"source schema changed: {provider}, {split} appears twice in sheet {sheet!r}")
            rows[key] = cells
        if not any(key[:2] == ("total", "total") for key in rows):
            raise SkillError(6, f"source schema changed: sheet {sheet!r} has no national total")
        title = text(next((cells.get(2) for _, cells in lines if cells.get(2)), ""))
        out[sheet] = {"rows": rows, "levels": {label: column for column, label in found.columns.items()}, "title": title,
                      "splits": {fold(split): split for (_, _, split), _ in found.rows}}
        out["providers"] = {fold(provider): (sector, provider) for (sector, provider, _), _ in found.rows if provider != "Total"} | out.get("providers", {})
        for _, cells in lines:
            note = re.search(r"Data for (\d{4}) should be treated as indicative", text(cells.get(2)))
            out["indicative"] = int(note[1]) if note else out["indicative"]
    # The summary sheet names some providers differently. Pair the names only when all three of their counts agree.
    out["other_names"] = {}
    counts: dict[tuple[object, ...], list[str]] = {}
    total = out[BY_ORIGIN]["levels"]["Total"]
    for key in out["providers"]:
        sector = fold(out["providers"][key][0])
        three = tuple(out[BY_ORIGIN]["rows"].get((sector, key, split), {}).get(total) for split in ("domestic", "international", "total"))
        counts.setdefault(three, []).append(key)
    for _, cells in sheet_rows(book, NAMES):
        three = (cells.get(4), cells.get(5), cells.get(6))
        name = text(cells.get(3))
        if len(counts.get(three, [])) == 1 and name and fold(name) != counts[three][0]:
            out["other_names"][counts[three][0]] = name
    return out


def split_year(title: str) -> int:
    found = re.search(r"\b(20\d\d)$", title)
    if not found:
        raise SkillError(6, f"source schema changed: a sheet titled {title!r} names no year")
    return int(found[1])


def counted_apart(data: dict[str, Any], joint: str, single: str) -> bool:
    """True when the sector's rows add up to its total closely enough, every year, that one row cannot sit inside the other."""
    rows, total = data[BY_YEAR]["rows"], data[BY_YEAR]["levels"]["Total"]
    sector = fold(data["providers"][fold(joint)][0])
    for year in data[BY_YEAR]["splits"]:
        counts = {provider: number(cells.get(total))[0] for (group, provider, split), cells in rows.items() if (group, split) == (sector, year)}
        published = counts.pop("total", None)
        if published is None or None in counts.values() or not {fold(joint), fold(single)} <= set(counts):
            return False
        # Students who completed at two providers push the sum a little over the total; a row counted twice would push it over by all of that row.
        if not -5 * len(counts) <= sum(counts.values()) - published < min(counts[fold(joint)], counts[fold(single)]):
            return False
    return True


def tell_overlap(data: dict[str, Any], chosen: set[str], meta: dict[str, Any]) -> None:
    names = {provider for _, provider in data["providers"].values()}
    for joint, single in TWO_NAMES.items():
        if chosen & {joint, single} and {joint, single} <= names:
            other = data["other_names"].get(fold(joint))
            also_called = f", and its summary table calls {joint!r} {other!r}" if other else ""
            apart = ("The names overlap but the counts do not: the sector's rows add up to its total, so neither row includes the other."
                     if counted_apart(data, joint, single) else "It does not say whether one row includes the other.")
            warn(meta, f"The source has separate rows for {joint!r} and {single!r}{also_called}. {apart} Check both before comparing years.")


def choose_providers(data: dict[str, Any], args: argparse.Namespace, meta: dict[str, Any]) -> list[tuple[str, str]]:
    """(sector, provider) as shown; a total has provider Total."""
    if args.sector:
        return [(SECTORS[args.sector], "Total")]
    if args.provider is None:
        return [("Total", "Total")]
    everyone = list(data["providers"].values())
    if args.provider == "all":
        tell_overlap(data, {provider for _, provider in everyone}, meta)
        return everyone
    names = [provider for _, provider in everyone]

    def also(name: str) -> list[str]:
        other = data["other_names"].get(fold(name))
        reversed_name = re.fullmatch(r"University of (\w+)", name)
        return [*([other] if other else []), *([f"{reversed_name[1]} University"] if reversed_name else [])]

    try:
        name = match_name(args.provider, names, "provider", aliases=SHORT, also=also, first_words=False)
    except SkillError as exc:
        raise SkillError(2, f"{exc}. Private providers are not named in the source; use --sector private") from exc
    tell_overlap(data, {name}, meta)
    return [pair for pair in everyone if pair[1] == name]


def choose_levels(data: dict[str, Any], sheet: str, args: argparse.Namespace, one: bool) -> list[str]:
    levels = list(data[sheet]["levels"])
    if args.level is None:
        return levels if one else ["Total"]
    if args.level == "all":
        return levels
    return [match_name(args.level, levels, "level", aliases=LEVELS)]


def build(data: dict[str, Any], sheet: str, providers: list[tuple[str, str]], splits: list[str], levels: list[str], shape: Any, meta: dict[str, Any]) -> list[dict[str, Any]]:
    table = data[sheet]
    out = []
    for sector, provider in providers:
        for split in splits:
            cells = table["rows"].get((fold(sector), fold(provider), fold(split)))
            for level in levels:
                value, note = number((cells or {}).get(table["levels"][level]))
                if cells is None:
                    note = "the source has no row for this; not a zero"
                year, extra = shape(split)
                row = {"provider": "All" if provider == "Total" else provider, "subsector": "All" if sector == "Total" else sector}
                other = data["other_names"].get(fold(provider))
                if other:
                    row["also_named"] = other
                out.append({**row, "year": year, **extra, "level": level, "value": value, "unit": "students", "note": note})
    if any(row["year"] == data["indicative"] for row in out):
        warn(meta, f"Figures for {data['indicative']} are indicative: the source says providers can keep reporting completions through the following year.")
    return out


def cmd_providers(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    years = {int(split): int(split) for split in data[BY_YEAR]["splits"].values() if YEAR.fullmatch(split)}
    if len(years) != len(data[BY_YEAR]["splits"]):
        raise SkillError(6, f"source schema changed: sheet {BY_YEAR!r} has rows that are not years")
    dated(meta, date(max(years), 12, 31), MAX_AGE_DAYS, "calendar year")
    picked = pick_years(args.year, years)
    providers = choose_providers(data, args, meta)
    if args.origin is None:
        levels = choose_levels(data, BY_YEAR, args, len(providers) == 1 and len(picked) == 1)
        rows = build(data, BY_YEAR, providers, [str(year) for year in picked], levels, lambda split: (int(split), {"origin": "all"}), meta)
        return limited(rows, args.limit, meta)
    year = split_year(data[BY_ORIGIN]["title"])
    if picked != [year]:
        raise SkillError(2, f"the source splits domestic and international students by provider for {year} only; leave out --origin for other years")
    known = data[BY_ORIGIN]["splits"]
    splits = [split for key, split in known.items() if key != "total"] if args.origin == "both" else [known.get(args.origin, args.origin)]
    levels = choose_levels(data, BY_ORIGIN, args, len(providers) == 1)
    return limited(build(data, BY_ORIGIN, providers, splits, levels, lambda split: (year, {"origin": split.lower()}), meta), args.limit, meta)


def cmd_fields(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data = open_workbook(TABLE, meta, read)
    year = split_year(data[BY_FIELD]["title"])
    dated(meta, date(year, 12, 31), MAX_AGE_DAYS, "calendar year")
    pick_years(args.year, {year: year})
    providers = choose_providers(data, args, meta)
    fields = list(data[BY_FIELD]["splits"].values())
    if args.field not in (None, "all"):
        fields = [match_name(args.field, fields, "field", aliases={"IT": "Information Technology", "Total": "Total"})]
    levels = choose_levels(data, BY_FIELD, args, len(providers) == 1 and len(fields) == 1)
    return limited(build(data, BY_FIELD, providers, fields, levels, lambda split: (year, {"field": split}), meta), args.limit, meta)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Students completing tertiary qualifications in New Zealand by provider, level and field", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str, years: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        who = command.add_mutually_exclusive_group()
        who.add_argument("--provider", help="one university, polytechnic or wānanga, or all; the default is the whole country")
        who.add_argument("--sector", choices=tuple(SECTORS), help="the published total for one kind of provider")
        command.add_argument("--level", help="for example bachelors, masters, doctorates or 'Certificates 4'; or total, or all")
        command.add_argument("--year", help=years)
        command.add_argument("--limit", type=positive_int, default=250, help="most rows to return (default 250)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    providers = add("providers", cmd_providers, "completions by provider and level", "latest (default), all, 2019 or 2016-2025")
    providers.add_argument("--origin", choices=("domestic", "international", "both"), help="split by domestic or international; newest year only")
    fields = add("fields", cmd_fields, "completions by broad field of study, newest year", "the newest year only")
    fields.add_argument("--field", help="one broad field, for example Health; total; or all (default)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
