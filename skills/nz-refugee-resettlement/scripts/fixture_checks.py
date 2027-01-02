#!/usr/bin/env python3
"""Offline checks on the settlement and arrivals tables of the June 2026 statistics pack; asylum claims are cut."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["settlement", "--place", "all"]


def check_live(found: list[dict[str, Any]]) -> None:
    places = {row["place"]: row["value"] for row in found}
    assert {"Christchurch", "Invercargill", "Total"} <= set(places) and places["Total"] > 200


def values(argv: list[str], book: Any = BOOK) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def line(book: Any, label: str, after: str) -> list[Any]:
    start = next(index for index, row in enumerate(book["Sheet1"]) if row[:1] == [after])
    return next(row for row in book["Sheet1"][start:] if row[:1] == [label])


def published_figures_are_returned() -> None:
    places = {row["place"]: row["value"] for row in rows(["settlement"], BOOK)}
    assert (places["Christchurch"], places["Nelson"], places["Total"]) == (137, 101, 1513) and len(places) == 14
    assert values(["arrivals", "--nationality", "Myanmar"]) == values(["arrivals", "--nationality", "Burma"]) == [346]
    assert values(["arrivals", "--nationality", "Haiti"]) == [7]
    assert values(["arrivals", "--nationality", "Syria", "--route", "family", "--year", "2024/25"]) == [26]
    assert values(["arrivals", "--nationality", "total", "--route", "sponsored", "--year", "2024-2026"]) == [104, 87, 6]


def every_table_adds_to_its_total() -> None:
    for argv in (["settlement"], ["arrivals"], ["arrivals", "--route", "family"], ["arrivals", "--route", "sponsored"]):
        sums: dict[str, int] = {}
        totals: dict[str, int] = {}
        for row in rows([*argv, "--year", "all", "--limit", "900"], BOOK):
            into = totals if "Total" in (row.get("place"), row.get("nationality")) else sums
            into[row["year"]] = into.get(row["year"], 0) + (row["value"] or 0)
        assert sums == totals and totals


def blanks_are_explained() -> None:
    small = rows(["arrivals", "--nationality", "Haiti", "--year", "2025"], BOOK)[0]
    assert small["value"] is None and "fewer than five" in small["note"]
    place = rows(["settlement", "--place", "Invercargill", "--year", "2020/21"], BOOK)[0]
    assert place["value"] is None and "other places add up" in place["note"]
    empty = rows(["arrivals", "--route", "sponsored", "--nationality", "Iraq", "--year", "2023"], BOOK)[0]
    assert empty["value"] is None and "fewer than five" not in empty["note"]


def a_blank_is_none_when_nothing_is_in_other() -> None:
    # Sponsorship 2025/26 is six people from Burundi and nobody else; family support 2020/21 has 0 in Other.
    for argv in (["--route", "sponsored", "--nationality", "Iraq", "--year", "2026"], ["--route", "sponsored", "--nationality", "Other", "--year", "2026"],
                 ["--route", "family", "--nationality", "Syria", "--year", "2021"]):
        row = rows(["arrivals", *argv], BOOK)[0]
        assert row["value"] is None and row["note"].endswith("so none were counted"), row
    book = copy.deepcopy(BOOK)
    line(book, "Total", "Refugee Family Support Category Arrivals by Nationality")[6] = 14
    assert "none were counted" not in rows(["arrivals", "--route", "family", "--nationality", "Syria", "--year", "2021"], book)[0]["note"]


def the_two_congos_stay_apart() -> None:
    assert rows(["arrivals", "--nationality", "DRC"], BOOK)[0]["nationality"] == "D.R. of Congo"
    assert "listed" not in warnings(["arrivals", "--nationality", "DRC"], BOOK)
    assert "lists Congo and D.R. of Congo separately" in warnings(["arrivals", "--nationality", "Congo"], BOOK)
    assert values(["arrivals", "--nationality", "DRC", "--route", "sponsored", "--year", "2025"]) == [10]


def a_part_year_is_flagged() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book["Sheet1"] if row and str(row[0]).startswith("Current to"))
    row[0] = "Current to 31 March 2026"
    assert "newest year is not complete" in warnings(["settlement"], book)
    assert "not complete" not in warnings(["settlement", "--year", "2025"], book)


def filters_never_guess() -> None:
    fails(2, "unknown place", ["settlement", "--place", "Atlantis"], BOOK)
    fails(2, "counted in Other and usually not named", ["arrivals", "--nationality", "Cuba"], BOOK)
    fails(2, "invalid choice", ["arrivals", "--route", "asylum"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    line(book, "Nelson", "Refugee Quota Settlement by Region")[11] = "S"
    found = {row["place"]: row for row in rows(["settlement"], book)}
    assert found["Nelson"]["value"] is None and "'S'" in found["Nelson"]["note"] and found["Christchurch"]["value"] == 137


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    line(book, "Refugee Quota Settlement by Region", "Refugee Quota Settlement by Region")[0] = "Settlement"
    fails(6, "found 0 tables titled", ["settlement"], book)
    book = copy.deepcopy(BOOK)
    line(book, "Total", "Refugee Quota Settlement by Region")[0] = "Sum"
    fails(6, "source schema changed", ["settlement"], book)
    book = copy.deepcopy(BOOK)
    book["Sheet1"] = [row for row in book["Sheet1"] if not (row and str(row[0]).startswith("Current to"))]
    fails(6, "does not say what date", ["settlement"], book)


CHECKS = [
    *common_checks(["settlement", "--place", "Nelson"], BOOK, stale_on=date(2027, 12, 1)),
    published_figures_are_returned, every_table_adds_to_its_total, blanks_are_explained, a_blank_is_none_when_nothing_is_in_other, the_two_congos_stay_apart, a_part_year_is_flagged,
    filters_never_guess, one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
