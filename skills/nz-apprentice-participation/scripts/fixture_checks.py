#!/usr/bin/env python3
"""Offline checks on a trimmed copy (every region, a few districts and fields) of the 2025 workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["area", "--region", "Canterbury"]


def check_live(found: list[dict[str, Any]]) -> None:
    row = found[0]
    assert row["area"] == "Canterbury" and row["value"] > 2000 and row["value"] >= row["of_which_new_zealand_apprentices"]


def values(argv: list[str], book: Any = BOOK) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert values(["area"]) == [59720] and rows(["area"], BOOK)[0]["of_which_new_zealand_apprentices"] == 56155
    row = rows(["area", "--region", "Canterbury"], BOOK)[0]
    assert (row["value"], row["of_which_new_zealand_apprentices"]) == (7670, 7130)
    assert values(["area", "--district", "Waikato"]) != values(["area", "--region", "Waikato"]) == [5695]
    assert values(["fields", "--region", "Canterbury", "--field", "architecture and building"]) == [3120]
    assert values(["fields", "--field", "Building", "--year", "2016-2017"]) == [16280, 17845]
    assert rows(["fields", "--field", "Building"], BOOK)[0]["field_level"] == "narrow"
    assert values(["fields"])[-1] == 59720


def the_auckland_contradiction_is_told() -> None:
    for argv in (["area", "--region", "Auckland"], ["area", "--district", "Auckland"], ["area", "--region", "all"], ["fields", "--region", "Auckland"]):
        said = warnings(argv, BOOK)
        assert "12,170" in said and "16,995" in said and "4,940 fewer" in said, argv
    assert "contradicts" not in warnings(["area", "--region", "Canterbury"], BOOK)
    book = copy.deepcopy(BOOK)
    both = [row for row in book["ITP.13"] if row[1:2] == ["Auckland"]]
    both[0][:] = both[1]
    assert "contradicts" not in warnings(["area", "--region", "Auckland"], book)


def filters_never_guess() -> None:
    fails(2, "unknown region", ["area", "--region", "Atlantis"], BOOK)
    fails(2, "unknown district", ["area", "--district", "Atlantis"], BOOK)
    fails(2, "Plumbing, Gasfitting and Drainlaying (detailed)", ["fields", "--field", "plumbing"], BOOK)
    fails(2, "unknown field", ["fields", "--field", "zebra"], BOOK)
    fails(2, "for 2025 only", ["fields", "--region", "Waikato", "--year", "2020"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book["ITP.13"] if row[1:2] == ["Canterbury"])
    row[11] = "S"
    found = rows(["area", "--region", "Canterbury", "--year", "2024-2025"], book)
    assert found[0]["value"] and found[1]["value"] is None and "'S'" in found[1]["note"]


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    book["ITP.13"][2][2] = "Trainees"
    fails(6, "is headed", ["area"], book)
    book = copy.deepcopy(BOOK)
    book["ITP.15"][0][1] = "Trainees by field of study 2016-2025"
    fails(6, "is titled", ["fields"], book)
    book = copy.deepcopy(BOOK)
    book["ITP.15"] = [row for row in book["ITP.15"] if row[1:2] != ["Total"]]
    fails(6, "lacks a table or its total", ["fields"], book)


CHECKS = [
    *common_checks(["area"], BOOK, stale_on=date(2027, 9, 1)),
    published_figures_are_returned, the_auckland_contradiction_is_told, filters_never_guess, one_odd_cell_does_not_hide_the_rest,
    a_changed_layout_is_refused,
]
