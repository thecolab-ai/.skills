#!/usr/bin/env python3
"""Donations and donation tax credits in New Zealand, from Inland Revenue's yearly statistics."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, run, same, show, tidy, year_label

PUBLISHER = "Inland Revenue"
LICENCE = "CC BY 4.0"
PAGE = "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/dtc/donation-tax-credit-statistics-datasets"
FILE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/revenue-and-refunds/"
        "donation-tax-credit-statistics/donation-tax-credit-statistics/2026-donation-tax-credits-statistics.xlsx")
MILLION = "NZD million"
TYPES = {"schools": ("schools and kindergartens", r"donation to schools"), "religious": ("religious organisations", r"donation to donee religious"),
         "other": ("other donee organisations", r"donation to other donee")}
TOTALS = {"number of claims": ("Claims", "claims"), "total amount of donation made $m": ("Donated", MILLION),
          "total amount of tax credit paid $m": ("Credit paid", MILLION), "average tax credit per claim $": ("Average credit per claim", "NZD")}
PAYROLL = (("Employers with payroll giving", "employers", r"number of employers"), ("Employees giving through payroll", "employees", r"number of employees"),
           ("Donated through payroll giving", MILLION, r"payroll giving donation"), ("Payroll giving credit", MILLION, r"payroll giving .*(credit|claim)"))
Rows = dict[int, dict[str, Any]]


def read(sheet: str) -> tuple[Rows, dict[str, Any], list[str]]:
    url, _, warnings = tablekit.linked_file(PAGE, r"/-/media/.*donation-tax-credits?-statistics.*\.xlsx(\?|$)", FILE)
    book = tablekit.Workbook(tablekit.fetch(url))
    main = book.sheet(r"tables.?\s?donation tax credits")
    drawn = next((m[1] for cells in main.values() if (m := re.search(r"Data extracted (\d{1,2} \w+ \d{4})", str(cells.get("A", ""))))), None)
    stamp = re.search(r"modified=(\d{14})", url)
    try:
        changed = datetime.strptime(stamp[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) if stamp else None
    except ValueError:
        changed = None
    try:
        extracted = datetime.strptime(drawn, "%d %B %Y").date().isoformat() if drawn else None
    except ValueError:
        extracted = None
    facts = {"download_url": url, "file_confirmed": not warnings,
             "released": changed.astimezone(tablekit.nztime.NZ).date().isoformat() if changed else None,
             "extracted": extracted}
    return main if sheet == "main" else book.sheet(sheet), facts, warnings


def below(rows: Rows, title: str, headers: int = 1) -> list[int]:
    """The row numbers after the row whose first cell starts with this title."""
    start = next((n for n in sorted(rows) if same(str(rows[n].get("A", ""))).startswith(title)), None)
    if start is None:
        raise Failure(6, f"source schema changed: no table titled {title!r}")
    after = [n for n in sorted(rows) if n > start]
    if len(after) < headers:
        raise Failure(6, f"source schema changed: missing header after {title!r}")
    return after


def column_like(head: dict[str, Any], pattern: str, taken: set[str] = frozenset()) -> str:  # type: ignore[assignment]
    found = [col for col, text in in_order(head) if col not in taken and re.match(pattern, same(str(text)))]
    if not found:
        raise Failure(6, f"source schema changed: no column like {pattern!r}")
    return found[0]


def answer(records, line, facts, warnings, reader, last_year, notes, chosen=()) -> Answer:
    end = date(last_year, 3, 31)
    warnings = warnings + tablekit.overdue(end, 905, "www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/dtc")
    if last_year in chosen:
        warnings.append(f"{last_year} is not complete: people have four years to claim, and Inland Revenue revises the last four years "
                        "with each release. Do not read a fall into the latest year as less giving.")
    return Answer(records, line, source_url=PAGE, publisher=PUBLISHER, licence=LICENCE, latest_data=f"tax year ended {tablekit.long_date(end)}",
                  warnings=warnings, skipped=reader.skipped, notes=notes, **facts)


def record(year: int, facts: dict[str, Any], got: tuple[Any, str | None], unit: str) -> dict[str, Any]:
    value = got[0] if got[0] is None else tidy(round(got[0], 2))
    return {"year_ended_march": year, **facts, "value": value, "unit": unit, **({"note": got[1]} if got[1] else {})}


def amount(r: dict[str, Any]) -> str:
    if r["value"] is None:
        return "not published"
    return {MILLION: f"${show(r['value'])} million", "NZD": f"${show(r['value'])}"}.get(r["unit"], f"{show(r['value'])}")


def by_recipient(rows: Rows) -> tuple[dict[str, str], Rows]:
    """The columns and years of the table of donations by receiving organisation."""
    after = below(rows, "donations declared to inland revenue by receiving organisation type")
    head = rows[after[0]]
    columns = {"all": column_like(head, "total donation")} | {key: column_like(head, pattern) for key, (_, pattern) in TYPES.items()}
    return columns, {year: rows[n] for n in after[1:] if (year := year_label(rows[n].get("A")))}


def totals(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read("main")
    after = below(rows, "aggregate donation tax credits")
    years = {col: year for col, value in in_order(rows[after[0]]) if (year := year_label(value))}
    named = {same(str(rows[n].get("A", ""))): rows[n] for n in after[1:6]}
    missing = [name for name in TOTALS if name not in named]
    if missing or len(years) < 2:
        raise Failure(6, f"source schema changed: the table of totals has no {', '.join(missing) or 'header of years'}")
    chosen, reader, records = choose_years(args, list(years.values())), Reader(), []
    columns, body = by_recipient(rows)
    for col, year in years.items():
        for name, (words, unit) in TOTALS.items():
            cell = named[name].get(col)
            if cell is None and words == "Donated":  # blank before 2020 here, but the table by organisation has it from 2012
                cell = body.get(year, {}).get(columns["all"])
            got = reader.number(f"{words}, {year}", cell) if year in chosen else None
            if got is not None:
                records.append(record(year, {"measure": words}, got, unit))
    notes = ["Donated is what people gave; credit paid is what Inland Revenue gave back. Payroll giving is not included."]
    if chosen[0] <= 2015:
        notes.append("Figures up to 2015 are estimates from a sample; from 2016 they count everyone.")
    return answer(records, lambda r: f"{r['year_ended_march']}  {r['measure']}: {amount(r)}", facts, warnings, reader, max(years.values()), notes, chosen)


def recipients(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read("main")
    columns, body = by_recipient(rows)
    chosen, reader, records = choose_years(args, list(body)), Reader(), []
    for year in chosen:
        for key, col in columns.items():
            if args.type is None or key == args.type:
                got = reader.number(f"{key}, {year}", body[year].get(col))
                if got is not None:
                    records.append(record(year, {"recipient": "all organisations" if key == "all" else TYPES[key][0], "measure": "Donated"}, got, MILLION))
    return answer(records, lambda r: f"{r['year_ended_march']}  Donated to {r['recipient']}: {amount(r)}", facts, warnings, reader, max(body),
                  ["Donations that someone claimed a credit for. Payroll giving is not included."], chosen)


def income(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read(r"tables.?\s?donation by categories")
    after = below(rows, "approved donation declared to inland revenue by taxable income band", headers=2)
    first, second = rows[after[0]], rows[after[1]]
    starts = [(col, year) for col, value in in_order(first) if (year := year_label(value))]
    if not starts or not same(str(second.get("A", ""))).startswith("taxable income"):
        raise Failure(6, "source schema changed: the income table has no header of years and types")
    columns: dict[int, dict[str, str]] = {}
    for i, (col, year) in enumerate(starts):
        stop = tablekit.column_index(starts[i + 1][0]) if i + 1 < len(starts) else 10**6
        own = {c: text for c, text in second.items() if tablekit.column_index(col) <= tablekit.column_index(c) < stop}
        columns[year] = {key: column_like(own, pattern) for key, (_, pattern) in TYPES.items()}
    body = []
    for n in after[2:]:
        body.append((str(rows[n].get("A", "")).strip(), rows[n]))
        if same(body[-1][0]) == "total":
            break
    if len(body) < 3 or same(body[-1][0]) != "total":
        raise Failure(6, "source schema changed: the income table has no Total row")
    chosen, reader, records = choose_years(args, list(columns)), Reader(), []
    for year in chosen:
        for key, col in columns[year].items():
            values = [cells.get(col) for _, cells in body]
            if all(isinstance(v, float) for v in values) and abs(sum(values[:-1]) - values[-1]) > 0.6:
                raise Failure(6, f"source schema changed: donations to {TYPES[key][0]} by income do not add up to their total for {year}")
        for band, cells in body:
            for key, col in columns[year].items():
                if args.type is None or key == args.type:
                    got = reader.number(f"{band}, {key}, {year}", cells.get(col))
                    if got is not None:
                        words = "all incomes" if same(band) == "total" else re.sub(r"(?<!\d)(\d{1,3})(\d{3})(?!\d)", r"\1,\2", band).replace(" above", " and over")
                        records.append(record(year, {"donor_taxable_income": words, "recipient": TYPES[key][0], "measure": "Donated"}, got, MILLION))
    return answer(records, lambda r: f"{r['year_ended_march']}  Income {r['donor_taxable_income']}, donated to {r['recipient']}: {amount(r)}",
                  facts, warnings, reader, max(columns), ["This is the total from everyone in the band, not per person. Payroll giving is not included."], chosen)


def payroll(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read("main")
    after = below(rows, "donation tax credits claimed via payroll giving")
    head, columns = rows[after[0]], {}
    for words, unit, pattern in PAYROLL:
        columns[(words, unit)] = column_like(head, pattern, set(columns.values()))
    body = {}
    for n in after[1:]:
        year = year_label(rows[n].get("A"))
        if year is None or year in body:
            break
        body[year] = rows[n]
    chosen, reader, records = choose_years(args, list(body)), Reader(), []
    for year in chosen:
        for (words, unit), col in columns.items():
            got = reader.number(f"{words}, {year}", body[year].get(col))
            if got is not None:
                records.append(record(year, {"measure": words}, got, unit))
    return answer(records, lambda r: f"{r['year_ended_march']}  {r['measure']}: {amount(r)}", facts, warnings, reader, max(body),
                  ["Payroll giving is separate from the claims in the other tables."])


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler, words in (("totals", totals, "claims, donations, credit paid and average credit"),
                                 ("recipients", recipients, "donations to schools, religious and other organisations"),
                                 ("income", income, "donations by the donor's taxable income"),
                                 ("payroll", payroll, "payroll giving")):
        command = sub.add_parser(name, help=words)
        if name in ("recipients", "income"):
            command.add_argument("--type", choices=tuple(TYPES), help="one kind of organisation; default: each")
        add_years(command, "year ended March")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=handler)
    return run(argv, parser, lambda args: args.handler(args), PAGE, PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
