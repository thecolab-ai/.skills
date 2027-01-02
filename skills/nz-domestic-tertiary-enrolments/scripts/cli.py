#!/usr/bin/env python3
"""Domestic students at New Zealand tertiary providers, by qualification level and ethnic group."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, pick, run, same, show, year_label

PUBLISHER = "Ministry of Education, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Tertiary Education - Domestic and international students by sub-sector, provider, and qualification type/level 2025",
         "table_url": "https://figure.nz/table/ivFVQB4WnSXttlXS",
         "dataset": "Tertiary Education Participation: Provider based enrolments 2025", "released": "2026-03"}
TOTAL = "Total people"
ALL = "All providers"
PROVIDERS = {"AUT": "Auckland University of Technology", "UoA": "University of Auckland", "VUW": "Victoria University of Wellington",
             "Ara": "Ara Institute of Canterbury", "CPIT": "Ara Institute of Canterbury", "EIT": "Eastern Institute of Technology",
             "UCOL": "Universal College of Learning", "MIT": "Manukau Institute of Technology",
             "NMIT": "Nelson Marlborough Inst of Technology", "NorthTec": "Northland Polytechnic",
             "SIT": "Southern Institute of Technology", "WITT": "Western Institute of Technology Taranaki",
             "Wintec": "Waikato Institute of Technology", "PTEs": "All private training establishments",
             "Total": ALL, "All": ALL, "New Zealand": ALL}
LEVELS = {"bachelor": "Bachelors degrees 7", "bachelors": "Bachelors degrees 7", "bachelor's": "Bachelors degrees 7",
          "bachelor degree": "Bachelors degrees 7", "bachelors degree": "Bachelors degrees 7",
          "master": "Masters 9", "master's": "Masters 9", "doctorate": "Doctorates 10", "doctorates": "Doctorates 10",
          "phd": "Doctorates 10", "total": TOTAL, "all": TOTAL, "honours": "Honours & postgrad. cert/dips. 8"}
GROUPS = {"Maori": "Māori", "Pacific": "Pacific Peoples", "Pasifika": "Pacific Peoples", "Asians": "Asian", "All": "Total"}
NOTES = ["Each student is counted once in every level, provider and group that applies and once in each total, so do not add rows up.",
         "Counts are rounded to the nearest 5 by the Ministry; 0 can mean one or two people.",
         "Private training establishments are counted only if they had government tuition funding, Youth Guarantee programmes, "
         "or students with loans or allowances."]
Rows = dict[int, dict[str, Any]]


def table(book: tablekit.Workbook, third: str) -> tuple[dict[str, str], dict[tuple[str, str, str], dict[int, dict[str, Any]]]]:
    """({column: level}, {(subsector, provider, group): {year: cells}}) of the sheet whose third heading is `third`.

    Names stand in merged cells whose hidden parts can hold other, older names, so a name
    is read from the first row of its block only.
    """
    head = ["subsector", "provider", third, "year"]
    for name in book.names:
        rows = book.sheet(re.escape(name))
        top = next((n for n in sorted(rows)[:6] if [same(str(rows[n].get(c, ""))) for c in "BCDE"] == head), None)
        if top is not None:
            break
    else:
        raise Failure(6, f"source schema changed: no sheet with the columns {', '.join(head)}")
    levels = {col: TOTAL if same(str(text)) == "total" else " ".join(str(text).split())
              for col, text in in_order(rows[top]) if col not in ("A", "B", "C", "D", "E")}
    if TOTAL not in levels.values() or len(set(levels.values())) != len(levels) or LEVELS["bachelors"] not in levels.values():
        raise Failure(6, "source schema changed: the qualification columns are not the ones expected")
    found: dict[tuple[str, str, str], dict[int, dict[str, Any]]] = {}
    subsector = provider = group = ""
    seen: set[str] = set()
    before = 9999
    for n in sorted(rows):
        year = year_label(rows[n].get("E")) if isinstance(rows[n].get("E"), float) else None
        if n <= top or year is None:
            continue
        cells = rows[n]
        if year <= before:  # a new block of years
            group = str(cells.get("D", "")).strip()
            if not group:
                raise Failure(6, f"source schema changed: row {n} starts a block without a name")
            if group in seen or not provider:  # the groups start again: the next provider
                seen, provider = set(), str(cells.get("C", "")).strip()
                subsector = str(cells.get("B", "")).strip() or subsector
                if not provider or not subsector:
                    raise Failure(6, f"source schema changed: row {n} starts a provider without a name")
            seen.add(group)
            if (subsector, provider, group) in found:
                raise Failure(6, f"source schema changed: {provider}, {group} is there twice")
            found[(subsector, provider, group)] = {}
        before = year
        found[(subsector, provider, group)][year] = cells
    return levels, found


def label(subsector: str, provider: str) -> str:
    if provider != "Total":
        return provider
    return ALL if subsector == "Total" else f"All {subsector[0].lower()}{subsector[1:]}"


def read() -> tuple[tablekit.Workbook, dict[str, Any], list[str]]:
    edition, warnings = tablekit.figure_edition(
        "tertiary provider qualification",
        r"Tertiary Education - Domestic and international students by sub-sector, provider, and qualification type/level \d{4}",
        "Ministry of Education", KNOWN)
    return tablekit.figure_workbook(edition), edition, warnings


def domestic(book: tablekit.Workbook):
    levels, found = table(book, "domestic or international")
    rows = {(sub, label(sub, provider)): years for (sub, provider, group), years in found.items() if group == "Domestic"}
    if (("Total", ALL)) not in rows:
        raise Failure(6, "source schema changed: the domestic total for all providers is missing")
    return levels, rows


def level_columns(levels: dict[str, str], asked: str | None) -> dict[str, str]:
    if asked is None:
        return levels
    wanted = pick(list(levels.values()), asked, "qualification level", LEVELS)
    return {col: name for col, name in levels.items() if name == wanted}


def records_for(rows, columns, chosen, reader, base) -> list[dict[str, Any]]:
    out = []
    for year in chosen:
        for col, name in columns.items():
            where = f"{base['provider']}, {base.get('ethnic_group', 'domestic')}, {name}, {year}"
            if year not in rows:
                reader.skip(where, "the year is missing for this provider")
                continue
            got = reader.number(where, rows[year].get(col))
            if got is None:
                continue
            value, note = got
            split = re.fullmatch(r"(.+?) (\d+(?:-\d+)?)", name)
            out.append({"year": year, **base, "qualification": split[1] if split else name,
                        **({"nzqf_level": split[2]} if split else {}), "value": value, "unit": "domestic students",
                        **({"note": note} if note else {})})
    return out


def answer(records, line, edition, warnings, reader, last_year) -> Answer:
    end = date(last_year, 12, 31)
    warnings = warnings + tablekit.overdue(end, 485, "www.educationcounts.govt.nz/statistics/tertiary-participation")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"calendar year {last_year}", warnings=warnings, skipped=reader.skipped, notes=NOTES,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def line(record: dict[str, Any]) -> str:
    level = f" (level {record['nzqf_level']})" if "nzqf_level" in record else ""
    group = f", {record['ethnic_group']}" if "ethnic_group" in record else ""
    return f"{record['year']}  {record['provider']}{group}, {record['qualification']}{level}: {show(record['value'])}"


def enrolments(args: argparse.Namespace) -> Answer:
    if args.provider is not None and args.subsector is not None:
        raise Failure(2, "use --provider or --subsector, not both")
    book, edition, warnings = read()
    levels, rows = domestic(book)
    years = sorted(set().union(*rows.values()))
    chosen, columns, reader = choose_years(args, years), level_columns(levels, args.level), Reader()
    if args.subsector is not None:
        sub = pick([key[0] for key in rows if key[0] != "Total"], args.subsector, "subsector",
                   {"PTEs": "Private training establishments", "university": "Universities", "polytechnic": "Polytechnics"})
        keys = [key for key in rows if key[0] == sub]
    else:
        name = pick([key[1] for key in rows], args.provider if args.provider is not None else ALL, "provider", PROVIDERS)
        keys = [key for key in rows if key[1] == name]
    records = [r for key in keys for r in records_for(rows[key], columns, chosen, reader, {"provider": key[1], "subsector": key[0]})]
    return answer(records, line, edition, warnings, reader, years[-1])


def ethnicity(args: argparse.Namespace) -> Answer:
    book, edition, warnings = read()
    _, whole = domestic(book)
    levels, found = table(book, "ethnic group")
    years = sorted(set().union(*found.values()))
    chosen, columns, reader = choose_years(args, years), level_columns(levels, args.level), Reader()
    name = pick([label(sub, provider) for sub, provider, _ in found], args.provider if args.provider is not None else ALL, "provider", PROVIDERS)
    blocks = {(sub, group): rows for (sub, provider, group), rows in found.items() if label(sub, provider) == name}
    groups = [group for _, group in blocks]
    if args.group is not None:
        groups = [pick(groups, args.group, "ethnic group", GROUPS)]
    sub = next(iter(blocks))[0]
    # The names here are the fragile part of the sheet: the totals must be those of the same provider in the main table.
    total, main = blocks.get((sub, "Total")), whole.get((sub, name))
    if total is None or main is None or any(total.get(y, {}).get(c) != main.get(y, {}).get(c) for y in years for c in levels):
        raise Failure(6, f"the ethnic group rows for {name} do not agree with its totals in the main table, so they are not given")
    records = [r for group in groups
               for r in records_for(blocks[(sub, group)], columns, chosen, reader, {"provider": name, "subsector": sub, "ethnic_group": group})]
    return answer(records, line, edition, warnings, reader, years[-1])


def providers(args: argparse.Namespace) -> Answer:
    book, edition, warnings = read()
    _, rows = domestic(book)
    last = max(set().union(*rows.values()))
    records = [{"provider": name, "subsector": sub} for sub, name in rows]
    return answer(records, lambda r: f"{r['provider']} ({r['subsector']})", edition, warnings, Reader(), last)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("enrolments", help="domestic students by qualification level")
    one.add_argument("--provider", help="a provider's name or common short name; default: all providers together")
    one.add_argument("--subsector", help="every provider in: universities, polytechnics, wānanga")
    two = sub.add_parser("ethnicity", help="domestic students by ethnic group and qualification level")
    two.add_argument("--provider", help="a provider's name or common short name; default: all providers together")
    two.add_argument("--group", help="European, Māori, Pacific Peoples, Asian, Other or Total; default: each")
    three = sub.add_parser("providers", help="the provider names that can be asked for")
    for command in (one, two):
        command.add_argument("--level", help="a qualification level, such as bachelors, masters, doctorates or total; default: each")
        add_years(command, "calendar year")
    for command, handler in ((one, enrolments), (two, ethnicity), (three, providers)):
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return run(argv, parser, lambda args: args.handler(args), KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
