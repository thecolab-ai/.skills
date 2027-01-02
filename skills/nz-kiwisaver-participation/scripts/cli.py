#!/usr/bin/env python3
"""Who contributes to KiwiSaver, at what rate, and who gets the government contribution."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from typing import Any

import irdbook
import tablekit as kit
from tablekit import InputError, SourceChanged

PAGE = f"{irdbook.SITE}/about-us/tax-statistics/kiwisaver/datasets"
FILE = irdbook.FILES + "kiwisaver-statistics/annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx"
RATES, CONTRIBUTED, BY_AGE, BY_INCOME = "Payments to providers 2", "Payments to Providers 3", "Govt contributions 1", "Govt contributions 2"
NO_RATE = "No contribution"
LEAST = 250  # figures in a whole workbook; the tests lower this


def june(year: int) -> str:
    return f"year ended 30 June {year}"


def percent(value: float | None) -> float | None:
    return None if value is None else round(value * 100, 2)


def read_rates(cells: irdbook.Cells, skips: irdbook.Skips) -> list[dict[str, Any]]:
    irdbook.expect(cells, 1, 1, "Number of KiwiSaver members by contribution rate", RATES)
    irdbook.expect(cells, 3, 1, "Contribution rate", RATES)
    dates = {col: kit.excel_date(text) for (row, col), text in cells.items() if row == 3 and col > 1}
    years = {col: when.year for col, when in dates.items() if when and when.month == 6}
    if not years or len(years) != len(dates) or sorted(years.values()) != list(range(min(years.values()), max(years.values()) + 1)):
        raise SourceChanged(f"sheet {RATES!r} no longer has one column for each June year")
    rows, line = [], 4
    while (label := cells.get((line, 1))) and not label.startswith("Technical"):
        share = kit.number(label)
        rate = f"{percent(share):g}%" if share is not None and 0 < share < 1 else label
        for col, year in years.items():
            key = {"table": "rates", "year": year, "rate": rate}
            fine, value = skips.value(cells.get((line, col)), key, f"{RATES}, {rate}, {year}")
            if fine and value is not None:  # a rate that did not exist yet has no cell
                rows.append({**key, "period": june(year), "members": value})
        line += 1
    if NO_RATE not in {row["rate"] for row in rows}:
        raise SourceChanged(f"sheet {RATES!r} no longer has the row {NO_RATE!r}")
    return sorted(rows, key=lambda row: row["year"])


def read_contributed(cells: irdbook.Cells, skips: irdbook.Skips) -> list[dict[str, Any]]:
    irdbook.expect(cells, 1, 1, "Members that have made a contribution to KiwiSaver through Inland Revenue or scheme provider, for the year ended 30 June", CONTRIBUTED)
    for col, heading in enumerate(("Year", "Total members", "Made a contribution", "%", "No contribution", "%"), 1):
        irdbook.expect(cells, 3, col, heading, CONTRIBUTED)
    rows, line = [], 4
    while re.fullmatch(r"20\d\d", cells.get((line, 1), "")):
        year = int(cells[line, 1])
        key = {"table": "contributed", "year": year}
        got = [skips.value(cells.get((line, col)), key, f"{CONTRIBUTED}, {year}, column {col}") for col in range(2, 7)]
        if all(fine and value is not None for fine, value in got):
            members, paid, share, unpaid, other = (value for _, value in got)
            rows.append({**key, "period": june(year), "members": members, "contributed": paid, "contributed_percent": percent(share),
                         "did_not_contribute": unpaid, "did_not_contribute_percent": percent(other)})
        elif all(fine for fine, _ in got):
            skips.items.append({**key, "said": f"{CONTRIBUTED}, {year}: a cell is blank"})
        line += 1
    if not rows:
        raise SourceChanged(f"sheet {CONTRIBUTED!r} has no year that can be read")
    return rows


def read_government(cells: irdbook.Cells, skips: irdbook.Skips, sheet: str, title: str, heading: str, by: str) -> list[dict[str, Any]]:
    irdbook.expect(cells, 1, 1, title, sheet)
    first = irdbook.expect(cells, 4, 1, heading, sheet)
    for col, name in enumerate(("Full", "Partial", "None", "Total"), 2):
        irdbook.expect(cells, 4, col, name, sheet)
    said = [found for text in cells.values() for found in re.findall(r"government contribution \(year ended 30 June (20\d\d)\)", text)]
    if len(set(said)) != 1:
        raise SourceChanged(f"sheet {sheet!r} no longer says which June year it is for")
    year = int(said[0])
    income_year = re.search(r"\((20\d\d) tax year\)", first)
    rows, line, last = [], 5, ""
    while (label := cells.get((line, 1))) and not label.startswith("Technical"):
        label = re.sub(r"^[a-z]\. ", "", re.sub(r"\s+", " ", label))
        key = {"table": by, "year": year, "group": label}
        got = {name: skips.value(cells.get((line, col)), key, f"{sheet}, {label}, {name}") for col, name in enumerate(("full", "partial", "none", "total"), 2)}
        if all(fine for fine, _ in got.values()):
            rows.append({**key, "period": june(year), "by": by, **({"income_tax_year": int(income_year[1])} if income_year else {}),
                         **{name: value for name, (_, value) in got.items()}})
        line, last = line + 1, label
    if not rows or last != "Total":
        raise SourceChanged(f"sheet {sheet!r} no longer ends with a Total row")
    return rows


def read(body: bytes) -> tuple[dict[str, list[dict]], dict[str, list[str]], irdbook.Skips]:
    book, skips = kit.Workbook(body), irdbook.Skips()
    cells = {name: book.sheet(name) for name in (RATES, CONTRIBUTED, BY_AGE, BY_INCOME)}
    tables = {
        "rates": read_rates(cells[RATES], skips),
        "contributed": read_contributed(cells[CONTRIBUTED], skips),
        "age": read_government(cells[BY_AGE], skips, BY_AGE, "Government contributions entitlement by age", "Age", "age"),
        "income": read_government(cells[BY_INCOME], skips, BY_INCOME, "Government contributions entitlement by income group", r"Income group \(20\d\d tax year\)", "income")}
    skips.check(sum(len(rows) * sum(isinstance(value, (int, float)) for value in rows[0].values()) for rows in tables.values()), LEAST)
    notes = dict(zip(tables, (irdbook.source_notes(cells[name]) for name in (RATES, CONTRIBUTED, BY_AGE, BY_INCOME))))
    return tables, notes, skips


def limits(group: str) -> tuple[float, float] | None:
    """Lowest and highest whole number that belongs to a group's label."""
    numbers = [int(text.replace(",", "")) for text in re.findall(r"\d[\d,]*", group)]
    if not numbers:
        return None
    if group.startswith("<="):
        return 0, numbers[0]
    if group.startswith("<"):
        return 0, numbers[0] - 1
    if group.startswith(">"):
        return numbers[0] + 1, float("inf")
    return numbers[0], float("inf") if group.endswith("+") else numbers[-1]


def whole(text: str, flag: str, most: float) -> int:
    value = kit.number(text.replace("$", ""))
    if value is None or not 0 <= value <= most:
        raise InputError(f"{flag} {text!r} must be a number from 0 to {most:,}")
    return int(-(-value // 1))  # 20,000.40 is above the group that ends at 20,000


def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
    copy = irdbook.fetch(FILE, read)
    tables, notes, skips = read(copy.body)
    warn = []
    if args.command == "government":
        if args.age and args.income:
            raise InputError("the age and income tables are separate, so use --age or --income, not both")
        by = args.by or ("income" if args.income else "age")
        if (args.age and by != "age") or (args.income and by != "income"):
            raise InputError(f"--by {by} does not go with the other option given")
        groups = {item["group"] for item in (*tables[by], *skips.items) if item["table"] == by}  # an unreadable group is still a group
        if args.age or args.income:
            asked = whole(args.age, "--age", 120) if args.age else whole(args.income, "--income", 1_000_000_000)
            groups = {group for group in groups if (edge := limits(group)) and edge[0] <= asked <= edge[1]}
        elif not args.by:
            groups = {"Total"}
        rows = [row for row in tables[by] if row["group"] in groups]
        title, last = f"KiwiSaver members by government contribution entitlement, by {by}", tables[by][-1]["year"]
        note = ["Entitlement to the government contribution, in full, in part or none, as counted by Inland Revenue. A blank is a group that cannot get it."]

        def fits(item: dict) -> bool:
            return item["table"] == by and item["group"] in groups
        query: dict[str, Any] = {"by": by, "groups": sorted(groups) if len(groups) < 5 else "every group"}
        low = high = last
    else:
        by = args.command
        rows = tables[by]
        years = sorted({row["year"] for row in rows} | {item["year"] for item in skips.items if item["table"] == by})  # an unreadable year is still a year
        low, high = irdbook.pick_years(args, years)
        rate = None
        if args.command == "rates" and args.rate:
            rate = pick_rate(args.rate, {item["rate"] for item in (*rows, *skips.items) if item["table"] == by})
        rows = [row for row in rows if low <= row["year"] <= high and rate in (None, row.get("rate"))]
        last = years[-1]
        if by == "rates":
            title = "KiwiSaver members by contribution rate"
            note = ["The rate is from each member's last payday in the year. Only contributions through PAYE count here, so 'No contribution' "
                    "is larger than in the contributed command."]
        else:
            title = "KiwiSaver members who made a contribution"
            note = ["Everyone who was a member at any time in the year, and contributions through Inland Revenue or a provider."]
        query = {"years": [low, high], **({"rate": rate} if rate else {})}

        def fits(item: dict) -> bool:
            return item["table"] == by and low <= item["year"] <= high and rate in (None, item.get("rate"))
        if not rows and rate and not any(map(fits, skips.items)):
            warn.append(f"The {rate} rate has no figure for {low}" + (f" to {high}." if high != low else "."))
    meta = irdbook.describe(copy, PAGE, FILE, title, date(last, 6, 30), 17, note)  # the 2026 figures came out in September 2026
    meta["source_notes"], meta["query"] = notes[by], query
    if warn:
        meta["empty_reason"] = warn[0] + " The rate may not have existed then."
    skips.report(meta, fits)
    rows = [{key: value for key, value in row.items() if key != "table"} for row in rows]
    return kit.page(rows, args, meta), meta


def pick_rate(asked: str, rates: set[str]) -> str:
    if kit.plain(asked) in ("none", "0", "no", "no contribution", "nothing"):
        return NO_RATE
    value = kit.number(asked.strip().rstrip("% "))
    label = f"{value:g}%" if value is not None else asked
    if label not in rates:
        raise InputError(f"--rate {asked!r} is not a published rate. Published: {', '.join(sorted(rates - {NO_RATE}, key=lambda text: float(text.rstrip('%'))))}, or none")
    return label


def build() -> argparse.ArgumentParser:
    parser = kit.Parser(description="KiwiSaver contribution rates and government contributions in New Zealand.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
    sub = commands.add_parser("rates", help="members at each contribution rate", allow_abbrev=False)
    irdbook.add_years(sub)
    sub.add_argument("--rate", help="one rate, such as 3.5%%, or none")
    sub = commands.add_parser("contributed", help="members who made any contribution, and who did not", allow_abbrev=False)
    irdbook.add_years(sub)
    sub = commands.add_parser("government", help="members entitled to the full, part or no government contribution", allow_abbrev=False)
    sub.add_argument("--by", choices=["age", "income"], help="list every age or income group")
    sub.add_argument("--age", help="the age group with this age")
    sub.add_argument("--income", help="the income group with this yearly income, such as 72000")
    for command in commands.choices.values():
        kit.add_paging(command, 100)
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def line(row: dict[str, Any]) -> str:
    def count(value: int | None) -> str:
        return "blank" if value is None else f"{value:,}"
    if "rate" in row:
        return f"{row['period']} | {row['rate']} | {count(row['members'])} members"
    if "contributed" in row:
        return (f"{row['period']} | {count(row['members'])} members | {count(row['contributed'])} contributed ({row['contributed_percent']}%) | "
                f"{count(row['did_not_contribute'])} did not ({row['did_not_contribute_percent']}%)")
    return (f"{row['period']} | {row['by']} {row['group']} | full {count(row['full'])} | part {count(row['partial'])} | "
            f"none {count(row['none'])} | total {count(row['total'])} members")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return kit.run(argv, build, answer, lambda: kit.base_meta(PAGE, irdbook.PUBLISHER, irdbook.LICENCE), line)


if __name__ == "__main__":
    raise SystemExit(main())
