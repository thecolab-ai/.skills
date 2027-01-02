#!/usr/bin/env python3
"""People and charges with name suppression in New Zealand courts. Totals only, never individuals."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, pick, run, show, tidy, year_label

PUBLISHER = "Ministry of Justice, via Figure.NZ"
LICENCE = "CC BY 4.0"
KNOWN = {"title": "Justice - People granted name suppression, by suppression type and offence type 2016–2025",
         "table_url": "https://figure.nz/table/INcMnYzWp2NDizH8",
         "dataset": "Justice Statistics: People granted name suppression 2025", "released": "2025-09-16"}
MINISTRY = "www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/"
TOTAL = "Total name suppression"
TYPES = [TOTAL, "Interim and final", "Interim only", "Final only"]
SHEETS = {("charges", "type"): "1a", ("charges", "outcome"): "1b", ("charges", "offence"): "1c", ("people", "type"): "2a",
          ("people", "outcome"): "2a", ("people", "offence"): "2b", ("people", "demographics"): "2c", ("people", "sentence"): "3a"}
Row = tuple[str, str, dict[str, Any]]


def table(book: tablekit.Workbook, number: str) -> tuple[dict[int, tuple[str, str]], list[Row]]:
    """({year: (count column, percentage column)}, [(suppression type, row label, cells)])."""
    rows = book.sheet(re.escape(number) + r"\..*")
    top = next((n for n in sorted(rows) if str(rows[n].get("A", "")).strip().casefold() == "name suppression type"), None)
    if top is None:
        raise Failure(6, f"source schema changed: table {number} has no header row")
    years = [(year_label(value), col) for col, value in in_order(rows[top]) if year_label(value)]
    half = len(years) // 2
    above = rows.get(top - 1, {})
    if (half < 2 or [y for y, _ in years[:half]] != [y for y, _ in years[half:]]
            or not str(above.get(years[0][1], "")).startswith("Number of")
            or not str(above.get(years[half][1], "")).startswith("Percentage of")):
        raise Failure(6, f"source schema changed: table {number} is not counts by year followed by percentages by year")
    columns = {year: (col, years[half + i][1]) for i, (year, col) in enumerate(years[:half])}  # type: ignore[misc]
    body: list[Row] = []
    kind = ""
    for n in sorted(rows):
        if n > top:
            kind = str(rows[n].get("A") or kind).strip()
            body.append((kind, str(rows[n].get("B", "")).strip(), rows[n]))
    return columns, body


def share(raw: Any) -> int | float | str | None:
    if isinstance(raw, float) and 0 <= raw <= 1:
        return tidy(raw * 100)
    return "<1" if str(raw).replace(" ", "") == "<1%" else None


def report(args: argparse.Namespace) -> Answer:
    edition, warnings = tablekit.figure_edition(
        "name suppression", r"Justice - People granted name suppression, by suppression type and offence type \d{4}[–-]\d{4}",
        "Ministry of Justice", KNOWN)
    if args.by == "type" and args.category is not None:
        raise Failure(2, "--category needs --by outcome, offence, sentence or demographics; for a suppression type use --type")
    unit = args.command
    columns, body = table(tablekit.figure_workbook(edition), SHEETS[(unit, args.by)])
    chosen, reader, records = choose_years(args, list(columns)), Reader(), []
    kinds = list(dict.fromkeys(kind for kind, _, _ in body))
    if TOTAL not in kinds and args.by != "type" or not set(TYPES[1:]) <= set(kinds):
        raise Failure(6, "source schema changed: the name suppression types are not the ones expected")
    if args.type is None:
        wanted = kinds if args.by == "type" else [TOTAL]
    else:
        wanted = kinds if args.type.strip().casefold() == "all" else [pick(kinds, args.type, "suppression type", {"total": TOTAL})]
    found: list[tuple[str, str, str, dict[str, Any]]] = []  # type, dimension, label, cells
    group = args.by
    for kind, text, cells in body:
        numbers = [cells.get(col) for col, _ in columns.values()]
        if args.by == "demographics" and text != "Total" and all(value is None for value in numbers):
            group = text.casefold()  # a heading: Gender, Ethnicity, Age group
            continue
        if args.by == "type" and unit == "people" and text != "Total":
            continue
        if text == "Total":
            group = args.by
        found.append((kind, group, text, cells))
    if args.category is not None:
        names = [re.sub(r"^\d+:\s*", "", text) for _, _, text, _ in found]
        category = pick(names, args.category, args.by if args.by != "demographics" else "group")
        found = [item for item, name in zip(found, names) if name == category]
    for kind, dimension, text, cells in found:
        if kind not in wanted:
            continue
        code = re.match(r"(\d+):\s*(.+)", text)
        extra: dict[str, Any] = {}
        if args.by == "demographics":
            extra = {"dimension": dimension if text != "Total" else "all", "group": text}
        elif args.by != "type":
            extra = {args.by: code[2] if code else text, **({"anzsoc_division": code[1]} if code else {})}
        for year in chosen:
            count, percent = columns[year]
            got = reader.number(f"{kind}, {text or 'all'}, {year}", cells.get(count))
            if got is None:
                continue
            value, note = got
            records.append({"year_ended_june": year, "suppression_type": kind, **extra, "value": value,
                            "unit": "convicted people" if args.by == "sentence" else "people" if unit == "people" else "finalised charges",
                            **({"share_percent": share(cells.get(percent))} if unit == "charges" or args.by != "type" else {}),
                            **({"note": note} if note else {})})
    if not records and not reader.skipped:
        raise Failure(6, "source schema changed: the table has no rows for this question")
    records.sort(key=lambda r: r["year_ended_june"])
    end = date(max(columns), 6, 30)
    if edition["released"] != KNOWN["released"]:
        warnings += tablekit.overdue(end, 455, MINISTRY)
    else:
        warnings.append("These figures end at June 2025. The Ministry of Justice published figures to June 2026 on 15 September 2026. They are not in this answer: "
                        f"open them at {MINISTRY}")
    notes = ["People are counted once a year, for their most serious finalised charge." if unit == "people"
             else "These are charges, not people: one person can have several.",
             "Automatic suppression is included. Youth Court cases are outside the breakdowns."]
    if args.by == "demographics":
        notes.append("A person can be in more than one ethnic group.")

    def line(r: dict[str, Any]) -> str:
        parts = [r["suppression_type"]] + ([f"{r['dimension']}: {r['group']}"] if "group" in r else [r[args.by]] if args.by in r else [])
        percent = f" ({r['share_percent']}%)" if r.get("share_percent") is not None else ""
        return f"{r['year_ended_june']}  {', '.join(parts)}: {show(r['value'])} {r['unit']}{percent}"

    return Answer(records, line, source_url=edition["table_url"], publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"year ended {tablekit.long_date(end)}", warnings=warnings, skipped=reader.skipped, notes=notes,
                  released=edition["released"], dataset=edition["dataset"], edition_confirmed=edition["confirmed_current"],
                  download_url=edition["table_url"] + "/download-source-dataset")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for unit, splits in (("people", ("type", "outcome", "offence", "sentence", "demographics")), ("charges", ("type", "outcome", "offence"))):
        command = sub.add_parser(unit, help=f"{unit} with name suppression")
        command.add_argument("--by", choices=splits, default="type")
        command.add_argument("--type", help="interim and final, interim only, final only, total, or all")
        command.add_argument("--category", help="one offence, outcome, sentence or group, as the source names it")
        add_years(command, "year ended June")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, report, KNOWN["table_url"], PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
