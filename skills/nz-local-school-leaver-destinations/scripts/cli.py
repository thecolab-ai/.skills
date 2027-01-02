#!/usr/bin/env python3
"""What school leavers enrol in the year after school, by district, city, region and Auckland local board."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, pick, run, same, show, tidy, year_label

PUBLISHER = "Ministry of Education, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Education - School leavers in their first year after leaving, by qualification level and territorial authority 2015–2025",
         "table_url": "https://figure.nz/table/hO8mysjpvPKaETRX",
         "dataset": "School Leavers: Time Series Data School Leavers Destinations 2025", "released": "2026-07"}
NZ, COUNCIL, BOARD, REGION = "New Zealand", "district or city", "Auckland local board", "region"
EACH = {"councils": COUNCIL, "local-boards": BOARD, "regions": REGION}
UNKNOWN = "Not Applicable"
ALIASES = {"Hutt City": "Lower Hutt City"}
TOTAL = "All leavers"
# {words: start of the heading in the source}
LEVELS = {"Bachelor's degree or above": "bachelors and above", "Certificates and diplomas, levels 3 to 7": "certificates diplomas 3",
          "Certificates, levels 1 and 2": "certificates 1", "Not enrolled in tertiary study": "not enrolled"}
PROVIDERS = {"University": "universities", "Polytechnic": "polytechnics", "Wānanga": "wananga",
             "Private training establishment": "private training", "Industry training": "industry training"}
Area = tuple[str, str]  # name, type
Table = dict[int, dict[Area, dict[str, tuple[Any, Any]]]]  # {year: {area: {words: (number, percent)}}}


def table(book: tablekit.Workbook, sheet: str, groups: dict[str, str], plain: str) -> Table:
    rows = book.sheet(sheet)
    first = next((n for n in sorted(rows) if isinstance(rows[n].get("B"), float) and year_label(rows[n]["B"])), None)
    if first is None:
        raise Failure(6, f"source schema changed: the sheet {sheet!r} has no years")
    # Headings span two or three rows; the lowest one above 'Number' and 'Percent' names the group.
    heads: dict[str, str] = {}
    units: dict[str, str] = {}
    for n in range(min(rows), first):
        for col, text in rows.get(n, {}).items():
            words = same(str(text))
            (units if words in ("number", "percent") else heads)[col] = words
    columns: dict[str, tuple[str, str | None]] = {}
    for words, start in (*groups.items(), (TOTAL, "total leavers")):
        found = [col for col, text in heads.items() if text.startswith(start)]
        percent = tablekit.column(tablekit.column_index(found[0]) + 1) if len(found) == 1 and words != TOTAL else None
        if len(found) != 1 or (percent and (units.get(found[0]), units.get(percent)) != ("number", "percent")):
            raise Failure(6, f"source schema changed: the sheet {sheet!r} has no number and percent for {words.lower()}")
        columns[words] = (found[0], percent)
    out: Table = {}
    for n in sorted(rows):
        year, name = year_label(rows[n].get("B")) if n >= first and isinstance(rows[n].get("B"), float) else None, " ".join(str(rows[n].get("C", "")).split())
        if year is None or not name:
            continue
        board = re.fullmatch(r"Auckland\s*-\s*(.+)", name)
        key = ((NZ, "national") if same(name) == "all leavers" else ("Auckland", COUNCIL) if board and same(board[1]) == "total"
               else (board[1], BOARD) if board else (name, plain))
        if key in out.setdefault(year, {}):
            raise Failure(6, f"source schema changed: {name} is there twice for {year}")
        out[year][key] = {words: (rows[n].get(a), rows[n].get(b) if b else None) for words, (a, b) in columns.items()}
    if any((NZ, "national") not in found for found in out.values()):
        raise Failure(6, f"source schema changed: the sheet {sheet!r} has a year with no total for all leavers")
    return out


def both(book: tablekit.Workbook, kind: str, groups: dict[str, str]) -> Table:
    """Councils and local boards, with the regions."""
    out = table(book, rf"\d+\. tla by {kind}", groups, COUNCIL)
    regions = table(book, rf"\d+\. reg council by {kind}", groups, REGION)
    if set(out) != set(regions):
        raise Failure(6, "source schema changed: districts and regions have different years")
    for year, found in regions.items():
        if found[(NZ, "national")][TOTAL] != out[year][(NZ, "national")][TOTAL]:
            raise Failure(6, f"source schema changed: districts and regions have different totals for {year}")
        out[year].setdefault(("Auckland", COUNCIL), found.get(("Auckland Region", REGION), {}))
        out[year].update({area: cells for area, cells in found.items() if area[0] != UNKNOWN})
    return out


def first_year_after(providers: Table, levels: Table) -> Table:
    """The provider sheets name a group by the year it left, though the heading says destination year; put them on the year after.

    The two kinds of sheet count the same leavers, so their totals show which year is meant."""
    whole = (NZ, "national")
    totals = {year: found[whole][TOTAL][0] for year, found in levels.items()}
    counted = {year: found[whole][TOTAL][0] for year, found in providers.items()
               if any(isinstance(found[whole][words][0], float) for words in PROVIDERS)}
    for shift in (1, 0):
        if counted and all(totals.get(year + shift) == total for year, total in counted.items()):
            return {year + shift: providers[year] for year in counted}
    raise Failure(6, "source schema changed: the leavers by provider and by level do not match, so the year of the provider figures is not certain")


def core(name: str) -> str:
    return re.sub(r"( (district|city|council|region|local board|area))+$", "", same(name))


def choose_area(areas: list[Area], asked: str) -> Area:
    names = {f"{name}": (name, kind) for name, kind in areas if name != UNKNOWN}
    if same(asked) in ("nz", "new zealand", "aotearoa", "total", "all leavers"):
        return (NZ, "national")
    exact = [area for name, area in names.items() if same(name) == same(asked)]
    if len(exact) == 1:
        return exact[0]
    alike = [area for area in names.values() if core(area[0]) == core(asked)]
    ending = same(asked).split()[-1:]
    if ending == ["region"]:
        alike = [area for area in alike if area[1] == REGION]
    elif ending and ending[0] in ("district", "city", "council"):
        alike = [area for area in alike if area[1] == COUNCIL]
    if len(alike) == 1:
        return alike[0]
    if len(alike) > 1:
        raise Failure(2, f"area {asked!r} is ambiguous; choose one of: {'; '.join(name for name, _ in alike)}")
    return names[pick(list(names), re.sub(r"(?i)\s+(local board|council)\s*$", "", asked), "area", ALIASES)]


def read(kind: str) -> tuple[Table, dict[str, Any], list[str]]:
    edition, warnings = tablekit.figure_edition(
        "school leavers territorial authority",
        r"Education - School leavers in their first year after leaving, by qualification level and territorial authority \d{4}[–-]\d{4}",
        "Ministry of Education", KNOWN)
    book = tablekit.figure_workbook(edition)
    levels = both(book, r"qual level", LEVELS)
    return (first_year_after(both(book, r"subsector", PROVIDERS), levels) if kind == "provider" else levels), edition, warnings


def answer(records, line, edition, warnings, reader, last_year, notes=None) -> Answer:
    warnings = warnings + tablekit.overdue(date(last_year, 12, 31), 605, "www.educationcounts.govt.nz")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"{last_year} (people who left school in {last_year - 1})", warnings=warnings, skipped=reader.skipped, notes=notes,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def destinations(args: argparse.Namespace) -> Answer:
    if args.area is not None and args.each is not None:
        raise Failure(2, "use --area or --each, not both")
    years, edition, warnings = read(args.command)
    areas = list(years[max(years)])
    if args.each:
        wanted = [area for area in areas if area[1] == EACH[args.each] and area[0] != UNKNOWN]
    else:
        wanted = [choose_area(areas, args.area if args.area is not None else NZ)]
    groups = LEVELS if args.command == "level" else PROVIDERS
    chosen, reader, records, small = choose_years(args, list(years)), Reader(), [], False
    for year in chosen:
        for area in wanted:
            cells = years[year].get(area)
            if not cells:
                reader.skip(f"{area[0]}, {year}", "the source has no row for this area")
                continue
            parts, total = [cells[words][0] for words in groups], cells[TOTAL][0]
            if all(isinstance(v, float) for v in (*parts, total)) and (sum(parts) > total + 1 or (args.command == "level" and sum(parts) < total - 1)):
                reader.skip(f"{area[0]}, {year}", "the parts do not add up to the leavers")
                continue
            small = small or (isinstance(total, float) and total < 30)
            for words in (*groups, TOTAL):
                got = reader.number(f"{area[0]}, {words.lower()}, {year}", cells[words][0])
                if got is None:
                    continue
                share = cells[words][1]
                records.append({"year": year, "left_school": year - 1, "area": area[0], "area_type": area[1], "destination": words,
                                "value": got[0], "unit": "school leavers", **({"note": got[1]} if got[1] else {}),
                                **({"percent_of_leavers": tidy(share)} if isinstance(share, float) and got[0] is not None else {})})
    notes = ["The area is where the last school was. Not enrolled does not mean out of work: the source does not say what they did."]
    if small:
        notes.append("Some of these groups have fewer than 30 leavers, so their percentages jump about from year to year.")

    def line(r: dict[str, Any]) -> str:
        share = f" ({r['percent_of_leavers']}%)" if "percent_of_leavers" in r else ""
        return f"{r['year']}  {r['area']} ({r['area_type']}), {r['destination']}: {show(r['value'])}{share}"

    return answer(records, line, edition, warnings, reader, max(years), notes)


def list_areas(args: argparse.Namespace) -> Answer:
    years, edition, warnings = read("level")
    records = [{"area": name, "area_type": kind} for name, kind in years[max(years)] if name != UNKNOWN]
    return answer(records, lambda r: f"{r['area']} ({r['area_type']})", edition, warnings, Reader(), max(years))


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, words in (("level", "by the highest level enrolled in, and not enrolled"), ("provider", "by the kind of place enrolled at")):
        command = sub.add_parser(name, help=words)
        command.add_argument("--area", help="a district, city, region or Auckland local board; default: New Zealand")
        command.add_argument("--each", choices=tuple(EACH), help="every area of one kind")
        add_years(command, "year after leaving school")
        command.set_defaults(handler=destinations)
    sub.add_parser("areas", help="the area names that can be asked for").set_defaults(handler=list_areas)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, lambda args: args.handler(args), KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
