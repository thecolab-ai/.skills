#!/usr/bin/env python3
"""Offline checks on a trimmed copy (2019 to 2025, a few areas) of the 2025 stand-downs workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import ask, common_checks, fails, fixture, rows

BOOK = fixture("workbook.json")
LIVE = ["area", "--region", "Waikato"]
REGIONS = "5. Regional Council"


def check_live(found: list[dict[str, Any]]) -> None:
    rate, cases = found
    assert rate["area"] == "Waikato Region" and 5 < rate["value"] < 200 and "per 1,000" in rate["unit"]
    assert cases["value"] > 500 and cases["unit"] == "stand-downs"


def values(argv: list[str], book: Any = BOOK) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert values(["area"]) == [36.138405, 28992]
    assert values(["area", "--region", "Waikato"]) == [48.209877, 4049]
    assert values(["area", "--district", "Waikato"]) == [62.857797, 606]
    assert values(["area", "--district", "Hamilton", "--measure", "cases", "--year", "2023-2025"]) == [2049, 1906, 1677]
    assert values(["breakdown", "--by", "ethnicity", "--group", "maori"]) == [66.958751, 13933]
    assert values(["breakdown", "--by", "equity-band", "--group", "most", "--measure", "rate"]) == [73.245523]
    assert values(["breakdown", "--by", "reason", "--measure", "cases"])[-1] == 28992


def overlaps_and_school_location_are_explained() -> None:
    assert "every ethnic group" in ask(["breakdown", "--by", "ethnicity"], BOOK)[1]["meta"]["basis"]
    assert "where the school is" in ask(["area", "--region", "Waikato"], BOOK)[1]["meta"]["basis"]


def places_resolve_without_guessing() -> None:
    fails(2, "use --region Auckland", ["area", "--district", "Auckland"], BOOK)
    assert values(["area", "--region", "Auckland", "--measure", "cases"]) == [8174]
    assert values(["area", "--region", "Chatham Islands", "--measure", "cases"]) == [1]
    fails(2, "unknown region", ["area", "--region", "Atlantis"], BOOK)
    fails(2, "unknown district", ["area", "--district", "Atlantis"], BOOK)
    fails(2, "unknown reason", ["breakdown", "--by", "reason", "--group", "vaping"], BOOK)
    fails(2, "not allowed with", ["area", "--district", "Hamilton", "--region", "Waikato"], BOOK)


def zero_and_blank_stay_apart() -> None:
    assert values(["area", "--region", "Chatham Islands", "--year", "2024"]) == [0, 0]
    found = rows(["area", "--region", "Not Applicable"], BOOK)
    assert [row["value"] for row in found] == [None, None] and all("not a zero" in row["note"] for row in found)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book[REGIONS] if row[1:2] == ["Waikato Region"])
    row[-1] = "S"
    found = rows(["area", "--region", "Waikato"], book)
    assert found[0]["value"] is None and "'S'" in found[0]["note"] and found[1]["value"] == 4049


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    sheets = "6a. Territorial Authority (AS)", "6b. Territorial Authority(Case)"
    book[sheets[0]], book[sheets[1]] = book[sheets[1]], book[sheets[0]]
    fails(6, "is not headed", ["area"], book)
    book = copy.deepcopy(BOOK)
    for row in book[REGIONS]:
        row[:] = ["Rate" if cell == "Age-standardised rates" else cell for cell in row]
    fails(6, "no Total for region rate", ["area"], book)


CHECKS = [
    *common_checks(["area", "--region", "Waikato"], BOOK, stale_on=date(2027, 11, 1)),
    published_figures_are_returned, overlaps_and_school_location_are_explained, places_resolve_without_guessing, zero_and_blank_stay_apart,
    one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
