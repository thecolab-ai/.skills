#!/usr/bin/env python3
"""How many families receive Working for Families tax credits, and how much, from Inland Revenue's workbook."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from typing import Any

import irdbook
import tablekit as kit
from tablekit import InputError, SourceChanged

PAGE = f"{irdbook.SITE}/about-us/tax-statistics/working-for-families-statistics/working-for-families-statistics-datasets"
FILE = irdbook.FILES + "social-policy/wff-stats/working-for-families-statistics.xlsx"
DATA, INCOME = "Working for families data", "Working for families income"
CREDITS = {"FTC": "Family Tax Credit", "CTC": "Child Tax Credit", "MFTC": "Minimum Family Tax Credit", "PTC": "Parental Tax Credit",
           "IWTC": "In-Work Tax Credit", "BSTC": "Best Start Tax Credit", "Total": "Any Working for Families credit"}
OLD_NAMES = {"family support": "FTC", "in work payment": "IWTC", "best start": "BSTC", "in work": "IWTC", "family tax credit": "FTC",
             "all credits": "Total", "wff": "Total", "minimum family": "MFTC", "parental": "PTC"}
MEASURES = {  # name: (words in the block's title, heading of the total column, unit)
    "families": (r"Working for Families tax credits - number of WFF claims with non-zero entitlement \(000s\)", r"Total number of families\*?", "thousand families"),
    "average": (r"Working for Families tax credits - average individual tax credit entitlement per family \(\$\)", r"Average \(per receiving family\)",
                "NZD a year per family receiving that credit"),
    "entitlement": (r"Working for Families Tax Credits - aggregate entitlements \(\$ ?million\)", "Total", "NZD millions"),
}
CHILDREN = r"Working for Families Tax Credits - number of children supported"
NOTES = ["Entitlements for a tax year, 1 April to 31 March, as worked out so far. Inland Revenue revises recent years.",
         "A family can get several credits, so the counts for each credit do not add up to the number of families."]


def tax_year(year: int) -> str:
    return f"tax year ended 31 March {year}"


def read_data(cells: irdbook.Cells, skips: irdbook.Skips) -> list[dict[str, Any]]:
    """The four blocks of one sheet: families, averages, totals and children, each found by its title."""
    rows: list[dict[str, Any]] = []
    titles = {row: re.sub(r"\s+", " ", text) for (row, col), text in cells.items() if col == 1}

    def start(pattern: str) -> int:
        found = [row for row, text in titles.items() if re.fullmatch(pattern, text, re.I)]
        if len(found) != 1:
            raise SourceChanged(f"sheet {DATA!r} has {len(found)} blocks titled {pattern!r}")
        irdbook.expect(cells, found[0] + 2, 1, "Tax Year", DATA)
        return found[0] + 2

    def lines(head: int) -> list[tuple[int, int, str | None]]:
        """(row, tax year, revision mark) down to the first row that is not a year."""
        out, row = [], head + 1
        while (row, 1) in cells or row <= head + 2:  # the children block has a second heading row and a blank one
            when = kit.excel_date(cells.get((row, 1), ""))
            if when:
                if when.month != 3 or (out and when.year != out[-1][1] + 1):
                    raise SourceChanged(f"sheet {DATA!r}, row {row}: tax years are no longer in order")
                out.append((row, when.year, {"R": "revised in this edition", "New": "new in this edition"}.get(cells.get((row, 10), ""))))
            elif (row, 1) in cells:
                break
            elif kit.number(cells.get((row, 2))) is not None:
                raise SourceChanged(f"sheet {DATA!r}, row {row} has figures without a tax year")
            row += 1
        if not out or kit.number(cells.get((row, 2))) is not None:
            raise SourceChanged(f"sheet {DATA!r}, row {row}: a line of figures has no tax year that can be read")
        return out

    def add(row: int, year: int, mark: str | None, col: int, measure: str, label: str, unit: str) -> None:
        key = {"year": year, "measure": measure, "credit": label}
        fine, value = skips.value(cells.get((row, col)), key, f"{measure}, {label}, {year}")
        if not fine:
            return
        if measure == "average" and value is not None:
            value = round(value, 2)  # older cells hold unrounded divisions
        rows.append({**key, "period": tax_year(year), "value": value, "unit": unit, **({"revision": mark} if mark else {}),
                     **({"not_published": "printed as '-' or blank"} if value is None else {})})

    for measure, (title, total, unit) in MEASURES.items():
        head = start(title)
        for col, code in enumerate(CREDITS, 2):
            irdbook.expect(cells, head, col, total if code == "Total" else code + r"(?: ?\(average per receiving family\))?", DATA)
        for row, year, mark in lines(head):
            for col, code in enumerate(CREDITS, 2):
                add(row, year, mark, col, measure, code, unit)
    head = start(CHILDREN)
    irdbook.expect(cells, head, 2, r"Total number of children \(000s\)", DATA)
    irdbook.expect(cells, head, 3, r"Number children per family \(count of families 000s\)", DATA)
    sizes = {col: irdbook.expect(cells, head + 1, col, r"\d\+? Child(?:ren)?", DATA) for col in range(3, 10)}
    for row, year, mark in lines(head):
        add(row, year, mark, 2, "children", "Total", "thousand children")
        for col, size in sizes.items():
            add(row, year, mark, col, "family size", f"families with {size.casefold()}", "thousand families")
    ends = {measure: max(row["year"] for row in rows if row["measure"] == measure) for measure in (*MEASURES, "children")}
    if len(set(ends.values())) != 1:
        raise SourceChanged(f"sheet {DATA!r}: the blocks end in different years: {ends}")
    return rows


def read_income(cells: irdbook.Cells, skips: irdbook.Skips) -> list[dict[str, Any]]:
    """Nine columns for each tax year, side by side."""
    rows: list[dict[str, Any]] = []
    blocks = {col: re.fullmatch(r"20(\d\d)-(\d\d) Tax Year", text) for (row, col), text in cells.items() if row == 8}
    if not blocks or None in blocks.values():
        raise SourceChanged(f"sheet {INCOME!r} no longer names its tax years on row 8")
    columns = {"entitlement": r"Total entitlement \(\$million\)", "ftc": r"FTC entitlement \(\$million\)", "iwtc": r"IWTC entitlement \(\$million\)",
               "bstc": r"BSTC entitlement \(\$million\)", "families": r"Number of families receiving WFF ?",
               "ftc_families": "Number of families receiving FTC", "iwtc_families": "Number of families receiving IWTC",
               "bstc_families": "Number of families receiving BSTC"}
    for first, found in sorted(blocks.items()):
        year = 2000 + int(found[2])
        irdbook.expect(cells, 9, first, r"Family income band\*", INCOME)
        for shift, pattern in enumerate(columns.values(), 1):
            irdbook.expect(cells, 9, first + shift, pattern, INCOME)
        line, last = 10, ""
        while (label := cells.get((line, first))) and not label.startswith("*"):
            band = re.sub(r"\s+", " ", label.strip("* ")).replace("$ ", "$")
            key = {"year": year, "band": band}
            got = {name: skips.value(cells.get((line, first + shift)), key, f"{band}, {year}, {name}") for shift, name in enumerate(columns, 1)}
            if all(fine for fine, _ in got.values()):
                rows.append({**key, "period": tax_year(year), **{name: value for name, (_, value) in got.items()}})
            line, last = line + 1, band
        if last != "All entitled families":
            raise SourceChanged(f"sheet {INCOME!r}: the {year} block no longer ends with 'All entitled families'")
    return rows


def read(body: bytes) -> tuple[list[dict], list[dict], irdbook.Skips]:
    book, skips = kit.Workbook(body), irdbook.Skips()
    data, income = read_data(book.sheet(DATA), skips), read_income(book.sheet(INCOME), skips)
    skips.check(len(data), LEAST)
    return data, income, skips


LEAST = 500  # figures in a whole workbook; the tests use a trimmed one


def limits(band: str) -> tuple[float, float] | None:
    """The lowest and highest income in a band's label."""
    numbers = [float(text.replace(",", "")) for text in re.findall(r"\d[\d,]*(?:\.\d+)?", band)]
    return (numbers[0], float("inf") if band.endswith("+") else numbers[1]) if numbers and (len(numbers) == 2 or band.endswith("+")) else None


def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
    copy = irdbook.fetch(FILE, read)
    data, income, skips = read(copy.body)
    years = sorted({row["year"] for row in data})
    title = {"income": "Working for Families entitlements by family income band"}.get(args.command, "Working for Families tax credits: families, children and entitlements")
    meta = irdbook.describe(copy, PAGE, FILE, title, date(years[-1], 3, 31), 32, NOTES)  # the 2025 figures came out in September 2026
    if args.command == "options":
        skips.report(meta, lambda item: True)
        return [{"option": "figures --year", "values": [str(year) for year in years]},
                {"option": "figures --measure", "values": [*MEASURES, "children", "family-size"]},
                {"option": "figures --credit", "values": [f"{code} ({name})" for code, name in CREDITS.items()]},
                {"option": "income --year", "values": sorted({str(row["year"]) for row in income})},
                {"option": "income --band", "values": [row["band"] for row in income if row["year"] == income[-1]["year"]]}], meta

    if args.command == "income":
        low, high = irdbook.pick_years(args, sorted({row["year"] for row in income}))
        rows = [row for row in income if low <= row["year"] <= high]
        if args.income is not None and args.band:
            raise InputError("use --income or --band, not both")
        bands = {row["band"] for row in rows}
        bands |= {item["band"] for item in skips.items if "band" in item and low <= item["year"] <= high}  # an unreadable band is still a band
        if args.income is not None:
            asked = kit.number(args.income.replace("$", ""))
            if asked is None or asked <= 0:
                raise InputError(f"--income {args.income!r} must be a yearly family income in dollars, such as 72000")
            bands = {band for band in bands if (edge := limits(band)) and edge[0] <= asked < edge[1] + 1}
        elif args.band:
            bands = {kit.choose(args.band, {band: set() for band in bands}, "--band", {"all families": "All entitled families", "total": "All entitled families"}, loose=True)}
        rows = [row for row in rows if row["band"] in bands]
        meta["notes"] += ["Entitlements are NZD millions for the whole band, not dollars per family. Family counts are single families, rounded to 10.",
                          "The Minimum Family Tax Credit has no column of its own here, because few families get it.",
                          "'Unknown' is families that have not filed a Working for Families return."]
        meta["query"] = {"years": [low, high], "bands": sorted(bands) if args.income or args.band else "every band"}
        skips.report(meta, lambda item: item.get("band") in bands and low <= item["year"] <= high)
        return kit.page(rows, args, meta), meta

    low, high = irdbook.pick_years(args, years)
    names = {"family-size": "family size"}.get(args.measure, args.measure)
    credit = "Total"
    if args.credit and args.credit.strip().casefold() == "all":
        credit = None
    elif args.credit:
        credit = kit.choose(args.credit, {code: {name} for code, name in CREDITS.items()}, "--credit", OLD_NAMES)
    if args.credit and args.measure in ("children", "family-size"):
        raise InputError("the number of children is not published by credit, so --credit cannot be used with it")

    def fits(row: dict) -> bool:
        if "measure" not in row or not low <= row["year"] <= high or (names and row["measure"] != names):
            return False
        if row["measure"] == "family size":
            return names == "family size"
        return row["measure"] == "children" and credit == "Total" or row["measure"] in MEASURES and credit in (None, row["credit"])

    rows = [{**row, **({"credit_name": CREDITS[row["credit"]]} if row["measure"] in MEASURES else {})} for row in data if fits(row)]
    rows.sort(key=lambda row: row["year"])
    if not rows:
        meta["empty_reason"] = "The number of children is published from the 2020 tax year on."
    if any(row["measure"] in ("children", "family size") for row in rows):
        meta["notes"].append("Inland Revenue refined how it counts children in this edition, so do not compare these with counts published earlier.")
    meta["query"] = {"years": [low, high], "measure": args.measure or "all", "credit": credit or "all"}
    skips.report(meta, fits)
    return kit.page(rows, args, meta), meta


def build() -> argparse.ArgumentParser:
    parser = kit.Parser(description="Working for Families statistics for New Zealand.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
    sub = commands.add_parser("figures", help="families, average and total entitlements, and children, by tax year", allow_abbrev=False)
    irdbook.add_years(sub)
    sub.add_argument("--measure", choices=[*MEASURES, "children", "family-size"], help="one kind of figure (default: all but family-size)")
    sub.add_argument("--credit", help="FTC, IWTC, BSTC, MFTC, CTC, PTC, their full names, or all (default: any credit)")
    kit.add_paging(sub, 100)
    sub = commands.add_parser("income", help="entitlements by family income band, from the 2020 tax year", allow_abbrev=False)
    irdbook.add_years(sub)
    sub.add_argument("--income", help="the band that holds this yearly family income, such as 72000")
    sub.add_argument("--band", help="a band as published, such as '$70,001 - 75,000', or total")
    kit.add_paging(sub, 100)
    commands.add_parser("options", help="years, measures, credits and income bands", allow_abbrev=False)
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def line(row: dict[str, Any]) -> str:
    if "option" in row:
        return f"{row['option']} | {', '.join(row['values'])}"
    if "band" in row:
        amounts = ", ".join(f"{name.upper()} {row[name]:,}" for name in ("ftc", "iwtc", "bstc") if row[name] is not None)
        total, families = (f"{row[name]:,}" if row[name] is not None else "not published" for name in ("entitlement", "families"))
        return f"{row['period']} | {row['band']} | {families} families | {total} NZD millions ({amounts})"
    value = "not published" if row["value"] is None else f"{row['value']:,} {row['unit']}"
    mark = f" | {row['revision']}" if "revision" in row else ""
    return f"{row['period']} | {row['measure']} | {row.get('credit_name') or row['credit']} | {value}{mark}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return kit.run(argv, build, answer, lambda: kit.base_meta(PAGE, irdbook.PUBLISHER, irdbook.LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
