#!/usr/bin/env python3
"""New Zealand school leavers who stayed at school to age 17, by region."""
from __future__ import annotations

import calendar
import sys

import figurenz
from figurenz import Dim, Table

PUBLISHER = "Ministry of Education, republished by Figure.NZ"


def cohort(year: str) -> str:
    """The Ministry counts a year's leavers from 1 March to the end of the next February."""
    after = int(year) + 1
    return f"left school 1 March {year} to {calendar.monthrange(after, 2)[1]} February {after}"


TABLES = {
    "region": Table(
        search="school leavers",
        title=r"Education - School leavers staying on at school to age 17, by region,? \d{4}\D\d{4}",
        slug="S95Ii0XJeDDSNmYm",
        provider="Ministry of Education",
        year="Year left school",
        period=cohort,
        ends=(2, 31, 1),
        due=20,
        min_rows=350,
        dims=[Dim("region", "Region", "Region Code", aliases={"Aotearoa": "New Zealand", "national": "New Zealand", "NZ": "New Zealand",
                                                              "unknown": "N/A"},
                  help="region, or New Zealand for the national figure"),
              Dim("show", "Unit", aliases={"percent": "Percentage", "%": "Percentage", "rate": "Percentage", "count": "Number"},
                  help="percentage or number")],
        notes=["The year is the leaving year, 1 March to the end of the next February, not a calendar year.",
               "These are people who left school in that year, not everyone of that age. Moves to another New Zealand school "
               "or to home schooling, and fee-paying international students, are not counted.",
               "N/A is leavers with no region recorded. They are in the New Zealand figure."],
    ),
}


def main(argv: list[str] | None = None) -> int:
    return figurenz.main(sys.argv[1:] if argv is None else argv, tables=TABLES, publisher=PUBLISHER,
                         about="Percentage and number of New Zealand school leavers who stayed to age 17, by region and year.")


if __name__ == "__main__":
    raise SystemExit(main())
