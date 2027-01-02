#!/usr/bin/env python3
"""Early childhood education enrolments by district, city, region and Auckland local board."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, pick, run, same, show, year_label

PUBLISHER = "Ministry of Education, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Early Childhood Education - Enrolments in licensed ECE services by territorial authority 2000–2025",
         "table_url": "https://figure.nz/table/C5OJ2c9d1z9KuIP1",
         "dataset": "Early Childhood Education Services: Time Series Data Participation in ECE 2025", "released": "2025-12"}
NZ, COUNCIL, BOARD, REGION = "New Zealand", "district or city", "Auckland local board", "region"
EACH = {"councils": COUNCIL, "local-boards": BOARD, "regions": REGION}
UNKNOWN = "Not applicable / Unknown"
CHANGED = 2014
MIXED = "attendance in the census week at services that file online, enrolment at those on paper"
ALIASES = {"Queenstown-Lakes District": "Queenstown", "Queenstown-Lakes": "Queenstown", "Hutt City": "Lower Hutt"}
Area = tuple[str, str]  # name, type


def table(book: tablekit.Workbook, sheet: str, plain: str) -> tuple[dict[str, int], dict[Area, dict[str, Any]]]:
    """({column: year}, {(area, type): cells}) of one sheet, up to its Total row."""
    rows = book.sheet(sheet)
    for top in sorted(rows)[:6]:
        years = {col: year_label(value) for col, value in in_order(rows[top]) if isinstance(value, float)}
        if len(years) > 5 and None not in years.values():
            break
    else:
        raise Failure(6, f"source schema changed: the sheet {sheet!r} has no header of years")
    found: dict[Area, dict[str, Any]] = {}
    for n in sorted(rows):
        text = " ".join(str(rows[n].get("B", "")).split())
        if n <= top or not text:
            continue
        if same(text) == "total":
            found[(NZ, "national")] = rows[n]
            return years, found  # type: ignore[return-value]
        board = re.fullmatch(r"Auckland:\s*(.+)", text)
        key = (board[1], BOARD) if board else (re.sub(r",\s*New Zealand$", "", text), plain)
        if key in found:
            raise Failure(6, f"source schema changed: {text} is there twice")
        found[key] = rows[n]
    raise Failure(6, f"source schema changed: the sheet {sheet!r} has no Total row")


def core(name: str) -> str:
    return re.sub(r"( (district|city|council|region|local board|area))+$", "", same(name))


def choose_area(areas: list[Area], asked: str) -> Area:
    names = {f"{name}": (name, kind) for name, kind in areas if name != UNKNOWN}
    if same(asked) in ("nz", "new zealand", "aotearoa", "total"):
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


def read() -> tuple[dict[Area, dict[int, Any]], dict[str, Any], list[str]]:
    """{area: {year: raw value}} of councils, local boards and regions."""
    edition, warnings = tablekit.figure_edition(
        "ece services", r"Early Childhood Education - Enrolments in licensed ECE services by territorial authority \d{4}[–-]\d{4}",
        "Ministry of Education", KNOWN)
    book = tablekit.figure_workbook(edition)
    areas: dict[Area, dict[int, Any]] = {}
    for sheet, plain in (("territorial authority - board", COUNCIL), ("regional council", REGION)):
        years, found = table(book, sheet, plain)
        for area, cells in found.items():
            areas.setdefault(area, {year: cells.get(col) for col, year in years.items()})
    return areas, edition, warnings


def answer(records, line, edition, warnings, reader, last_year, notes=None) -> Answer:
    warnings = warnings + tablekit.overdue(date(last_year, 6, 30), 540, "www.educationcounts.govt.nz/statistics/participation")
    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"census week in June {last_year}", warnings=warnings, skipped=reader.skipped, notes=notes,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def enrolments(args: argparse.Namespace) -> Answer:
    if args.area is not None and args.each is not None:
        raise Failure(2, "use --area or --each, not both")
    areas, edition, warnings = read()
    if args.each:
        wanted = [area for area in areas if area[1] == EACH[args.each]]
    else:
        wanted = [choose_area(list(areas), args.area if args.area is not None else NZ)]
    years = sorted(areas[wanted[0]])
    chosen, reader, records = choose_years(args, years), Reader(), []
    for year in chosen:
        for name, kind in wanted:
            got = reader.number(f"{name}, {year}", areas[(name, kind)].get(year))
            if got is None:
                continue
            records.append({"census_june": year, "area": name, "area_type": kind, "value": got[0], "unit": "enrolments",
                            "basis": MIXED if year >= CHANGED else "enrolment, attended or not",
                            **({"note": got[1]} if got[1] else {})})
    if chosen[0] < CHANGED <= chosen[-1]:
        warnings = warnings + ["The count changed in 2014: services that file online report attendances, not enrolments. That was about 40 percent of services "
                               "in 2014 and 90 percent in 2022. The Ministry says these figures should not be compared with earlier years."]
    return answer(records, lambda r: f"{r['census_june']}  {r['area']} ({r['area_type']}): {show(r['value'])}", edition, warnings, reader,
                  max(years), ["These are enrolments, not children: a child at two services is counted twice.",
                               "The area is where the service is. Home-based care is counted at the provider's office."])


def list_areas(args: argparse.Namespace) -> Answer:
    areas, edition, warnings = read()
    records = [{"area": name, "area_type": kind} for name, kind in areas if name != UNKNOWN]
    return answer(records, lambda r: f"{r['area']} ({r['area_type']})", edition, warnings, Reader(), max(areas[(NZ, "national")]))


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("enrolments", help="ECE enrolments in the June census")
    one.add_argument("--area", help="a district, city, region or Auckland local board; default: New Zealand")
    one.add_argument("--each", choices=tuple(EACH), help="every area of one kind")
    add_years(one, "June census")
    two = sub.add_parser("areas", help="the area names that can be asked for")
    for command, handler in ((one, enrolments), (two, list_areas)):
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return run(argv, parser, lambda args: args.handler(args), KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
