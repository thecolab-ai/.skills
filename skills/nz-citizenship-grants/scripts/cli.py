#!/usr/bin/env python3
"""People granted New Zealand citizenship by country of birth, from the Department of Internal Affairs' yearly file."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

from figurenz import (
    ROOT, YEAR, ArgumentParser, SkillError, Table, dated, fold, limited, match_name, number, open_workbook, pick_years,
    positive_int, run, sheet_rows, text, warn,
)
from workbook import Workbook

TABLE = Table(
    query="granted citizenship by country",
    title=r"Citizenship - Granted citizenship by country \d{4}-\d{4}",
    provider="Department of Internal Affairs",
    slug="tynV0S5RiKdKWke8",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Department of Internal Affairs, republished by Figure.NZ"
BASIS = "People granted citizenship in each calendar year, by the country of birth they gave. Excludes citizenship by descent."
MAX_AGE_DAYS = 430  # a calendar year comes out the following January
PUBLISHED, COMBINED = "Original data", "Aggregated data"
KINDS = {PUBLISHED: "country name as recorded", COMBINED: "Figure.NZ total of this country's recorded names"}
ALIASES = {
    "UK": "United Kingdom", "Britain": "United Kingdom", "Great Britain": "United Kingdom",
    "USA": "United States of America", "US": "United States of America", "America": "United States of America",
    "South Korea": "Republic of Korea", "Korea, Republic of": "Republic of Korea",
    "North Korea": "Democratic People's Republic of Korea", "Holland": "Netherlands", "The Netherlands": "Netherlands",
    "Czechia": "Czech Republic", "Viet Nam": "Vietnam", "Macau": "Macao (SAR)", "Macao": "Macao (SAR)",
    "UAE": "United Arab Emirates", "DRC": "Democratic Republic of the Congo", "PNG": "Papua New Guinea",
    "Russian Federation": "Russia", "Soviet Union": "Union of Soviet Socialist Republics", "USSR": "Union of Soviet Socialist Republics",
    "Turkiye": "Turkey", "Bosnia": "Bosnia-Herzegovina", "Bosnia and Herzegovina": "Bosnia-Herzegovina", "Trinidad": "Trinidad and Tobago", "Unknown": "UNKNOWN COUNTRY",
}
# Recorded names that Figure.NZ's combined rows carry under a newer name.
NEWER_NAME = {
    "Burma": "Myanmar", "Swaziland": "eSwatini", "Eswatini": "eSwatini", "Macedonia": "North Macedonia", "Cabo Verde": "Cape Verde",
    "East Timor": "Timor-Leste", "Gambia": "The Gambia", "Ivory Coast": "Cote d'Ivoire", "Kyrgyz Republic": "Kyrgyzstan",
    "Iran (Islamic Republic of)": "Iran", "Brunei Darussalam": "Brunei", "Syrian Arab Republic": "Syria", "Island of Jersey": "Jersey",
    "Pitcairn": "Pitcairn Islands", "Pitcairn Island": "Pitcairn Islands", "Saint Lucia": "St Lucia",
    "Saint Vincent and the Grenadines": "St Vincent and the Grenadines", "South Africa, Union of": "South Africa",
}

Data = tuple[dict[int, int], dict[str, dict[str, dict[int, object]]]]


def base(label: str) -> str:
    """'Iran (aggregated)' -> 'Iran'."""
    return re.sub(r"\s*\((?:aggregated|including [^)]*)\)$", "", label)


def read(book: Workbook) -> Data:
    """(year -> column, kind -> country -> cells)."""
    years: dict[int, int] = {}
    found: dict[str, dict[str, dict[int, object]]] = {PUBLISHED: {}, COMBINED: {}}
    for _, cells in sheet_rows(book, "Data"):
        if text(cells.get(2)) == "Country of Birth":
            here = {int(text(value)): column for column, value in cells.items() if YEAR.fullmatch(text(value))}
            if years and here != years:
                raise SkillError(6, "source schema changed: the two parts of the file have different years")
            years = here
        kind, name = text(cells.get(1)), text(cells.get(2))
        if kind in found and name:
            if name in found[kind]:
                raise SkillError(6, f"source schema changed: {name!r} is listed twice")
            found[kind][name] = cells
        elif kind:
            raise SkillError(6, f"source schema changed: unknown row type {kind!r}")
    if not years or "Total" not in found[PUBLISHED] or len(found[PUBLISHED]) < 3:
        raise SkillError(6, "source schema changed: no years, countries or Total in the file")
    total = found[PUBLISHED]["Total"]
    years = {year: column for year, column in years.items() if isinstance(total.get(column), (int, float))}
    if not years:
        raise SkillError(6, "source schema changed: Total has no figures")
    return years, found


def record(kind: str, name: str, year: int, cell: object) -> dict[str, Any]:
    if text(cell) == ".":  # the source's mark for none; the rows add up to Total only when it counts as nothing
        value, note = 0, "shown as '.' by the source, meaning none"
    else:
        value, note = number(cell)
    return {"country_of_birth": name, "year": year, "row_type": KINDS[kind], "value": value, "unit": "people granted citizenship", "note": note}


def years_for(args: argparse.Namespace, meta: dict[str, Any], years: dict[int, int]) -> list[int]:
    dated(meta, date(max(years), 12, 31), MAX_AGE_DAYS, "year")
    return pick_years(args.year, {year: year for year in years})


def cmd_country(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    years, data = open_workbook(TABLE, meta, read)
    names = [name for name in data[PUBLISHED] if name != "Total"]
    try:
        name = match_name(args.name, names, "country", aliases=ALIASES, first_words=False)
    except SkillError as unknown:
        combined = [label for label in data[COMBINED] if fold(base(label)) == fold(args.name)]
        if not combined:
            raise unknown
        name = ""
    else:
        combined = [label for label in data[COMBINED] if fold(base(label)) in (fold(name), fold(NEWER_NAME.get(name, name)))]
    chosen = [(COMBINED, label) for label in combined] + [(PUBLISHED, name)] * bool(name)
    if combined and name:
        warn(meta, "This country was recorded under more than one name. The Figure.NZ total row already includes the other row: use one, never the sum.")
    key = fold(name or base(combined[0]))
    others = [other for other in names if other != name and f" {key} " in f" {fold(other)} " and any(text(data[PUBLISHED][other].get(c)) not in (".", "", "0") for c in years.values())]
    if others:
        warn(meta, f"Other recorded names that contain {name or base(combined[0])!r}: {'; '.join(others)}.")
    wanted = years_for(args, meta, years)
    return limited([record(kind, label, year, data[kind][label].get(years[year])) for year in wanted for kind, label in chosen], args.limit, meta)


def cmd_total(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    years, data = open_workbook(TABLE, meta, read)
    wanted = years_for(args, meta, years)
    return limited([{**record(PUBLISHED, "all countries", year, data[PUBLISHED]["Total"].get(years[year])), "row_type": "published total"} for year in wanted], args.limit, meta)


def cmd_top(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    years, data = open_workbook(TABLE, meta, read)
    wanted = years_for(args, meta, years)
    if len(wanted) != 1:
        raise SkillError(2, "top needs one --year")
    listed = [record(PUBLISHED, name, wanted[0], cells.get(years[wanted[0]])) for name, cells in data[PUBLISHED].items() if name != "Total"]
    listed = sorted((row for row in listed if row["value"]), key=lambda row: (-row["value"], row["country_of_birth"]))
    warn(meta, "Listed by recorded name, so a country recorded under several names is split. Check one with the country command.")
    return limited(listed, args.limit, meta)


def cmd_countries(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    years, data = open_workbook(TABLE, meta, read)
    dated(meta, date(max(years), 12, 31), MAX_AGE_DAYS, "year")
    listed = [{"country_of_birth": name, "row_type": KINDS[kind]} for kind, rows in data.items() for name in rows if name != "Total"]
    if args.match:
        listed = [row for row in listed if fold(args.match) in fold(row["country_of_birth"])]
    return listed


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="People granted New Zealand citizenship, by country of birth", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text_: str, limit: int | None = 200) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text_, allow_abbrev=False)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        if limit:
            command.add_argument("--year", help="latest (default), all, 2019 or 2015-2025")
            command.add_argument("--limit", type=positive_int, default=limit, help=f"most rows to return (default {limit})")
        command.set_defaults(func=func)
        return command

    add("country", cmd_country, "grants to people born in one country").add_argument("name", help="country, for example India or UK")
    add("total", cmd_total, "grants to everyone")
    add("top", cmd_top, "countries of birth with the most grants in one year", 20)
    add("countries", cmd_countries, "country names the source uses", None).add_argument("--match", help="only names containing this")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
