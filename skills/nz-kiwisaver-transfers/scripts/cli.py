#!/usr/bin/env python3
"""How many KiwiSaver transfers between providers there were, by month and by June year."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from typing import Any

import irdbook
import tablekit as kit
from tablekit import InputError, SourceChanged

PAGE = f"{irdbook.SITE}/about-us/tax-statistics/kiwisaver/datasets"
FOLDER = irdbook.FILES + "kiwisaver-statistics/"
ANNUAL = FOLDER + "annual-kiwisaver-statistics/annual-kiwisaver-stats.xlsx"
MONTHLY = FOLDER + "monthly-kiwisaver-data/monthly-kiwisaver-data.xlsx"
MONTHS = ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun"]
UNIT = "transfers"
NOTES = ["Transfers between KiwiSaver schemes, counted when a member leaves. One person can transfer more than once, so this is not a "
         "count of people. The files do not say which schemes they left or joined.",
         "Not counted: moves in the provisional period just after joining, scheme mergers, and moves between complying funds."]
REVIEW = "December 2021 is far above any other month because the outcomes of the default provider review took effect then."


def month_end(year: int, month: int) -> date:
    return kit.months_after(date(year, month, 1), 1) - timedelta(days=1)


def month_name(key: str) -> str:
    return date(int(key[:4]), int(key[5:]), 1).strftime("%B %Y")


def read_annual(body: bytes) -> tuple[dict[str, int], dict[str, int], irdbook.Skips]:
    """Months from a grid of month by June year, and the printed yearly totals."""
    book, skips = kit.Workbook(body), irdbook.Skips()
    name = "Transfers 3"
    cells = book.sheet(name)
    irdbook.expect(cells, 1, 1, "Number of member transfers between scheme providers, by month", name)
    irdbook.expect(cells, 3, 1, "Month", name)
    first = {col: re.fullmatch(r"(20\d\d)-(\d\d)", text) for (row, col), text in cells.items() if row == 3 and col > 1}
    if not first or None in first.values() or any(int(found[2]) != (int(found[1]) + 1) % 100 for found in first.values()):
        raise SourceChanged(f"sheet {name!r} no longer has one column for each June year")
    months: dict[str, int] = {}
    for line, short in enumerate(MONTHS, 4):
        irdbook.expect(cells, line, 1, short, name)
        for col, found in first.items():
            number = (line + 2) % 12 + 1  # July is on row 4
            key = f"{int(found[1]) + (number < 7)}-{number:02d}"
            fine, value = skips.value(cells.get((line, col)), {"period": key}, f"{name}, {key}")
            if fine and value is not None:
                months[key] = value
    name = "Transfers 4"
    cells = book.sheet(name)
    irdbook.expect(cells, 1, 1, "Number of member transfers between scheme providers for the year ended 30 June", name)
    irdbook.expect(cells, 4, 1, "Total", name)
    years: dict[str, int] = {}
    for (row, col), text in cells.items():
        if row != 3 or col == 1:
            continue
        when = kit.excel_date(text)
        if not when or when.month != 6:
            raise SourceChanged(f"sheet {name!r} has a column that is not a June year: {text!r}")
        fine, value = skips.value(cells.get((4, col)), {"period": str(when.year)}, f"{name}, {when.year}")
        if fine and value is not None:
            years[str(when.year)] = value
    skips.check(len(months) + len(years), LEAST_ANNUAL)
    return months, years, skips


def read_monthly(body: bytes) -> tuple[dict[str, int], irdbook.Skips]:
    """The latest months, one column each."""
    name, skips = "Scheme Transfer", irdbook.Skips()
    cells = kit.Workbook(body).sheet(name)
    irdbook.expect(cells, 1, 1, "KiwiSaver Scheme Transfers", name)
    irdbook.expect(cells, 9, 1, "Transfers", name)
    irdbook.expect(cells, 10, 1, "Total", name)
    months: dict[str, int] = {}
    for (row, col), text in cells.items():
        if row != 9 or col == 1:
            continue
        when = kit.excel_date(text)
        if not when:
            raise SourceChanged(f"sheet {name!r} has a column that is not a month: {text!r}")
        key = when.isoformat()[:7]
        fine, value = skips.value(cells.get((10, col)), {"period": key}, f"{name}, {key}")
        if fine and value is not None:
            months[key] = value
    skips.check(len(months), 6)
    return months, skips


LEAST_ANNUAL = 60


def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
    if args.command == "yearly":
        copy = irdbook.fetch(ANNUAL, read_annual)
        _, years, skips = read_annual(copy.body)
        low, high = irdbook.pick_years(args, sorted(map(int, years)))
        meta = irdbook.describe(copy, PAGE, ANNUAL, "KiwiSaver transfers between providers by June year", date(max(map(int, years)), 6, 30), 17, NOTES)
        if low <= 2022 <= high:
            meta["notes"].append(REVIEW)
        meta["query"] = {"years": [low, high]}
        skips.report(meta, lambda item: len(item["period"]) == 4 and low <= int(item["period"]) <= high)
        return kit.page([{"year": year, "period": f"year ended 30 June {year}", "value": years[str(year)], "unit": UNIT}
                         for year in range(low, high + 1) if str(year) in years], args, meta), meta

    for flag, text in (("--month", args.month), ("--from", args.start), ("--to", args.end)):
        if text is not None and text != "latest" and not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", text):
            raise InputError(f"{flag} must be a month such as 2026-11, not {text!r}")
    if args.month and (args.start or args.end):
        raise InputError("use --month, or --from and --to, not both")
    found: dict[str, int] = {}
    skipped: list[dict] = []
    copies, failed, differ = [], [], []
    for url, read in ((ANNUAL, read_annual), (MONTHLY, read_monthly)):  # the monthly file is newer, so it is read last and wins
        try:
            copy = irdbook.fetch(url, read)
            months, *_, skips = read(copy.body)
        except (kit.nzfetch.FetchError, SourceChanged) as exc:
            failed.append((url, exc))
            continue
        copies.append((url, copy))
        differ += [key for key in months if key in found and found[key] != months[key]]
        found.update(months)
        skipped += skips.items
    if not copies:
        raise failed[0][1]
    known = sorted(found)
    low, high = (args.month or args.start or "latest"), (args.month or args.end or "latest")
    low, high = (known[-1] if low == "latest" and not args.end else known[0] if low == "latest" else low), known[-1] if high == "latest" else high
    if args.end and not args.start:
        low = known[0]
    if low > high:
        raise InputError(f"--from {low} is after --to {high}")
    if low < known[0] or high > known[-1]:
        gap = " One of the two files could not be read, so some months may be missing." if failed else ""
        raise InputError(f"months from {known[0]} to {known[-1]} are published here.{gap} Earlier years are in the yearly command")
    url, copy = copies[-1]
    meta = irdbook.describe(copy, PAGE, url, "KiwiSaver transfers between providers by month", month_end(int(known[-1][:4]), int(known[-1][5:])), 3, NOTES)
    meta["files"] = [{"download_url": link, "retrieved_at": one.retrieved_at} for link, one in copies]
    meta["warnings"] += [text for _, one in copies[:-1] for text in one.warnings]
    if low <= "2021-12" <= high:
        meta["notes"].append(REVIEW)
    changed = [key for key in differ if low <= key <= high]
    if changed:
        meta["warnings"].append(f"The two files print different figures for {', '.join(changed)}. The monthly file's are given.")
    for link, exc in failed:
        what = "months after the last June" if link == MONTHLY else "months older than about a year"
        kit.partly(meta, f"the file with {what} could not be read ({kit.nzfetch.error_text(exc)[:160]})")
    meta["query"] = {"months": [low, high]}
    skips = irdbook.Skips()
    skips.items = [item for item in skipped if item["period"] not in found]
    skips.report(meta, lambda item: len(item["period"]) == 7 and low <= item["period"] and (item["period"] <= high or high == known[-1]))
    missing = [key for key in every_month(low, high) if key not in found and key not in {item["period"] for item in skips.items}]
    if missing:
        kit.partly(meta, f"no figure is published for {', '.join(missing[:12])}")
    return kit.page([{"month": key, "period": month_name(key), "value": found[key], "unit": UNIT} for key in known if low <= key <= high], args, meta), meta


def every_month(low: str, high: str) -> list[str]:
    day, out = date(int(low[:4]), int(low[5:]), 1), []
    while day.isoformat()[:7] <= high:
        out.append(day.isoformat()[:7])
        day = kit.months_after(day, 1)
    return out


def build() -> argparse.ArgumentParser:
    parser = kit.Parser(description="KiwiSaver transfers between scheme providers in New Zealand.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
    sub = commands.add_parser("monthly", help="transfers in a month or a range of months, from July 2021", allow_abbrev=False)
    sub.add_argument("--month", help="one month, YYYY-MM, or latest (default latest)")
    sub.add_argument("--from", dest="start", metavar="MONTH", help="first month of a range, YYYY-MM")
    sub.add_argument("--to", dest="end", metavar="MONTH", help="last month of a range, YYYY-MM")
    irdbook.add_years(commands.add_parser("yearly", help="transfers in years ended 30 June, from 2012", allow_abbrev=False))
    for command in commands.choices.values():
        kit.add_paging(command, 100)
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return kit.run(argv, build, answer, lambda: kit.base_meta(PAGE, irdbook.PUBLISHER, irdbook.LICENCE), ["period", "value"])


if __name__ == "__main__":
    raise SystemExit(main())
