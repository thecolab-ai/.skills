#!/usr/bin/env python3
"""Returns and income of trusts and estates in New Zealand, from Inland Revenue's yearly statistics."""
from __future__ import annotations

import argparse
import re
from datetime import date, datetime, timezone
from typing import Any

import tablekit
from tablekit import Answer, Failure, Parser, Reader, add_years, choose_years, in_order, run, same, show, tidy, year_label

PUBLISHER = "Inland Revenue"
LICENCE = "CC BY 4.0"
PAGE = "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/trusts-and-estates-statistics/income-of-trusts-and-estates-statistics-datasets"
FILE = ("https://www.ird.govt.nz/-/media/project/ir/home/documents/about-us/tax-statistics---current/revenue-and-refunds/"
        "trusts-and-estates-statistics/trusts-and-estates-statistics/trusts-and-estates-statistics-spreadsheet.xlsx")
MILLION = "NZD million"
# command: {words: (group of columns in the source, pattern for the joined heading, unit)}
COLUMNS = {
    "returns": {"Returns filed": ("number", r"total ir6 returns", "returns"), "Nil income or a loss": ("number", r"nil income or loss", "returns"),
                "Positive income": ("number", r"number with positive income", "returns")},
    "income": {"Total income": ("amount", r"total income\b", MILLION), "Dividends": ("amount", r"total gross dividend", MILLION),
               "Interest": ("amount", r"total gross interest", MILLION), "Business": ("amount", r"total net business", MILLION),
               "Residential rent": ("amount", r"total net residential rental", MILLION), "Other": ("amount", r"other income", MILLION)},
    "allocation": {"Beneficiary income": ("amount", r"(allocated as )?beneficiary income", MILLION),
                   "Trustee income": ("amount", r"(allocated as )?trustee income", MILLION),
                   "Beneficiary share": ("percent", r"(allocated as )?beneficiary income", "percent"),
                   "Trustee share": ("percent", r"(allocated as )?trustee income", "percent")},
}


def read() -> tuple[dict[int, dict[str, Any]], dict[str, Any], list[str]]:
    url, _, warnings = tablekit.linked_file(PAGE, r"/-/media/.*trusts-and-estates-statistics.*\.xlsx(\?|$)", FILE)
    rows = tablekit.Workbook(tablekit.fetch(url)).sheet(r"table.*trusts? and estates?\s*")
    stamp = re.search(r"modified=(\d{14})", url)
    try:
        changed = datetime.strptime(stamp[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) if stamp else None
    except ValueError:
        changed = None
    return rows, {"download_url": url, "file_confirmed": not warnings,
                  "released": changed.astimezone(tablekit.nztime.NZ).date().isoformat() if changed else None}, warnings


def revisions(marks: dict[int, str], chosen: list[int]) -> list[str]:
    """Which of the years in the answer the source marks as revised or new."""
    changed = [str(year) for year in chosen if marks.get(year) == "r"]
    new = [str(year) for year in chosen if marks.get(year) == "new"]
    return ([f"Revised in this release: {', '.join(changed)}."] if changed else []) + ([f"New in this release: {', '.join(new)}."] if new else [])


def value_and_note(got: tuple[Any, str | None], unit: str) -> dict[str, Any]:
    value = got[0] if got[0] is None else tidy(round(got[0], 2))
    return {"value": value, "unit": unit, **({"note": got[1]} if got[1] else {})}


def words(r: dict[str, Any]) -> str:
    if r["value"] is None:
        return "not published"
    if r["unit"] == MILLION:
        return f"{'-' if r['value'] < 0 else ''}${show(abs(r['value']))} million"
    return f"{show(r['value'])} {r['unit']}"


def layout(rows: dict[int, dict[str, Any]]) -> tuple[dict[str, dict[str, str]], dict[int, dict[str, Any]], dict[int, str]]:
    """The column of every measure, the row of every tax year, and the revision marks."""
    top = next((n for n in sorted(rows) if same(str(rows[n].get("A", ""))) == "tax year"), None)
    first = next((n for n in sorted(rows) if top and n > top and year_label(rows[n].get("A"))), None)
    if top is None or first is None:
        raise Failure(6, "source schema changed: no table by tax year")
    # Three groups (number filing, amount, percent) stand above the headings, each over its first column.
    groups = []
    for col, text in in_order(rows.get(top - 1, {})):
        label = same(str(text))
        kind = label.split(" ")[0]
        if kind == "amount" and label not in ("amount $million", "amount $m"):
            raise Failure(6, "source schema changed: expected amounts in millions of dollars")
        groups.append((tablekit.column_index(col), kind))
    heads: dict[str, str] = {}
    for n in range(top, first):
        for col, text in rows.get(n, {}).items():
            heads[col] = f"{heads.get(col, '')} {same(str(text))}".strip()

    def group(col: str) -> str:
        return next((name for index, name in reversed(groups) if index <= tablekit.column_index(col)), "")
    columns: dict[str, dict[str, str]] = {}
    for command, measures in COLUMNS.items():
        for name, (kind, pattern, _) in measures.items():
            found = [col for col, text in heads.items() if col != "A" and group(col) == kind and re.match(pattern, text)]
            if len(found) != 1:
                raise Failure(6, f"source schema changed: {len(found)} columns for {name.lower()}")
            columns.setdefault(command, {})[name] = found[0]
    body = {}
    for n in sorted(n for n in rows if n >= first):
        year = year_label(rows[n].get("A"))
        if year is None and not any(col in rows[n] for col in heads if col != "A"):
            continue
        if year is None or year in body:
            raise Failure(6, f"source schema changed: missing, invalid or duplicate tax year in row {n}")
        body[year] = rows[n]
    last = max(tablekit.column_index(col) for measures in columns.values() for col in measures.values())
    marks = {year: str(text).strip().lower() for year, row in body.items() for col, text in row.items() if tablekit.column_index(col) > last}
    return columns, body, marks


def add_up(year: int, row: dict[str, Any], columns: dict[str, dict[str, str]]) -> None:
    total = row.get(columns["income"]["Total income"])
    sources = [row.get(col) for name, col in columns["income"].items() if name != "Total income"]
    shares = [row.get(columns["allocation"][name]) for name in ("Beneficiary income", "Trustee income")]
    for parts, what in ((sources, "sources of income"), (shares, "trustee and beneficiary income")):
        known = [v for v in parts if isinstance(v, float)]
        odd = [v for v in parts if not isinstance(v, float) and same(str(v)) not in ("n a", "na")]
        if isinstance(total, float) and not odd and abs(sum(known) - total) > 1:
            raise Failure(6, f"source schema changed: the {what} do not add up to the total for {year}")


def figures(args: argparse.Namespace) -> Answer:
    rows, facts, warnings = read()
    columns, body, marks = layout(rows)
    chosen, reader, records = choose_years(args, list(body)), Reader(), []
    for year in chosen:
        add_up(year, body[year], columns)
        for name, col in columns[args.command].items():
            got, unit = reader.number(f"{name}, {year}", body[year].get(col)), COLUMNS[args.command][name][2]
            if got is not None and unit == "percent" and got[0] is not None:
                if not 0 <= got[0] <= 1:
                    raise Failure(6, "source schema changed: a share is not a fraction")
                got = (got[0] * 100, got[1])
            if got is not None:
                records.append({"tax_year_ended_march": year, "measure": name, **value_and_note(got, unit)})
    end = date(max(body), 3, 31)
    notes = ["Trusts and estates are counted together, from the returns they filed (IR6)."]
    if args.command == "income":
        notes.append("Total income is after claimed losses and expenses.")
        if chosen[-1] >= 2020:
            notes.append("The separate residential rent figure covers only properties subject to the residential property deduction rules.")
        if chosen[0] < 2020 <= chosen[-1]:
            notes.append("Residential rent was part of business income until 2019, so business income does not compare across 2020.")
    if args.command != "returns" and 2024 in chosen:
        notes.append("2024 is far above the years around it. Inland Revenue puts this down to companies paying dividends to trusts before the "
                     "trustee rate rose to 39% on 1 April 2024 for non-estate trusts with over $10,000 in trustee income. See www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/trusts-and-estates-statistics/trusts-ir6")
    return Answer(records, lambda r: f"{r['tax_year_ended_march']}  {r['measure']}: {words(r)}", source_url=PAGE, publisher=PUBLISHER, licence=LICENCE,
                  latest_data=f"tax year ended {tablekit.long_date(end)}",
                  warnings=warnings + tablekit.overdue(end, 905, "www.ird.govt.nz/about-us/tax-statistics"),
                  skipped=reader.skipped, notes=notes + revisions(marks, chosen), **facts)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("returns", "returns filed, with a loss and with income"), ("income", "total income and its sources"),
                       ("allocation", "income kept by trustees and passed to beneficiaries")):
        command = sub.add_parser(name, help=text)
        add_years(command, "tax year ended March")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, figures, PAGE, PUBLISHER)


if __name__ == "__main__":
    raise SystemExit(main())
