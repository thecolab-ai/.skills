#!/usr/bin/env python3
"""Yearly gambling losses, turnover and prizes in New Zealand, by type of gambling."""
from __future__ import annotations

import argparse
import sys

import figurenz
import tablekit as kit
from figurenz import Dim, Table

PUBLISHER = "Department of Internal Affairs, republished by Figure.NZ"
POKIES = "Gaming Machines (outside casinos)"
LOTTO = "NZ Lotteries Commission"
TAB = "TAB New Zealand"
TOTAL = "Total Gambling Operators"

TABLES = {
    "expenditure": Table(
        search="gambling",
        title=r"Gambling - Gambling operators financial statistics by type \(Actual\) \d{4}\D\d{4}",
        slug="sDPYkBevnoh0ZIrF",
        provider="Department of Internal Affairs",
        year="Financial Year",
        period=lambda year: f"financial year {year}",
        ends=(6, 30, 0),
        due=22,
        min_rows=150,
        dims=[Dim("type", "Gambling operator type", loose=True, help="pokies, lotto, tab, casinos or total",
                  aliases={"pokies": POKIES, "pokie machines": POKIES, "gaming machines": POKIES, "class 4": POKIES, "slot machines": POKIES,
                           "lotto": LOTTO, "lottery": LOTTO, "lotteries": LOTTO, "tab": TAB, "racing": TAB, "sports betting": TAB,
                           "casino": "Casinos", "total": TOTAL, "all gambling": TOTAL}),
              Dim("measure", "Measure", default="Expenditure", help="expenditure (money lost), turnover, prizes, or dividends (the TAB's prizes)",
                  aliases={"losses": "Expenditure", "lost": "Expenditure", "loss": "Expenditure", "spending": "Expenditure",
                           "dividends": "Prizes (dividends)", "TAB dividends": "Prizes (dividends)"})],
        notes=["Expenditure is the money gamblers lost: what they bet less what was paid out in prizes.",
               "Turnover counts the same dollar each time it is bet again. It is not what people spent.",
               "Dollars of the day, not adjusted for inflation, and national figures only. Financial years mostly end on 30 June, "
               "but some operators balance on another date.",
               "The TAB's prizes are published apart, as 'Prizes (dividends)'. A list of 'Prizes' does not have them."],
    ),
}


def route(args: argparse.Namespace) -> str:
    """One table. Someone who asks for the TAB's prizes means what the source calls its dividends."""
    if args.command == "figures" and args.type and args.measure and kit.plain(args.measure) == "prizes":
        names = TABLES["expenditure"].dims[0].aliases
        if kit.plain(args.type) in {kit.plain(TAB), *(kit.plain(name) for name, label in names.items() if label == TAB)}:
            args.measure = "dividends"
    return "expenditure"


def main(argv: list[str] | None = None) -> int:
    return figurenz.main(sys.argv[1:] if argv is None else argv, tables=TABLES, publisher=PUBLISHER, route=route,
                         about="New Zealand gambling expenditure, turnover and prizes in NZD millions, by type and financial year.")


if __name__ == "__main__":
    raise SystemExit(main())
