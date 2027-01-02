#!/usr/bin/env python3
"""Offline checks on a trimmed copy (a few providers, two fields, three years) of the 2025 completions workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["providers", "--provider", "University of Auckland", "--level", "bachelors"]


def check_live(found: list[dict[str, Any]]) -> None:
    row = found[0]
    assert row["provider"] == "University of Auckland" and 2000 < row["value"] < 12000


def values(argv: list[str], book: Any = BOOK) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    auckland = ["--provider", "University of Auckland"]
    assert values(["providers", *auckland, "--level", "bachelors"]) == [4845]
    assert values(["providers", *auckland, "--level", "Bachelors degrees 7", "--origin", "both"]) == [4040, 800]
    assert values(["fields", *auckland, "--field", "IT", "--level", "bachelors"]) == [435]
    assert values(["providers", "--level", "total"]) == [144320]
    assert values(["providers", "--sector", "private", "--level", "total"]) == [33395]
    assert values(["providers", "--sector", "wananga", "--level", "total", "--origin", "domestic"]) == [20700]
    assert len(values(["providers", *auckland])) == 11


def provider_names_are_not_guessed() -> None:
    assert rows(["providers", "--provider", "Auckland University"], BOOK)[0]["provider"] == "University of Auckland"
    fails(2, "University of Otago; Otago Polytechnic", ["providers", "--provider", "Otago"], BOOK)
    fails(2, "use --sector private", ["providers", "--provider", "Atlantis College"], BOOK)
    # The provider sheet for 2025 drops the macrons that the yearly one has.
    assert values(["providers", "--provider", "te wananga o aotearoa", "--origin", "domestic", "--level", "total"]) == [16325]


def overlapping_rows_are_told() -> None:
    row = rows(["providers", "--provider", "Unitec", "--level", "total"], BOOK)[0]
    assert (row["provider"], row["also_named"], row["value"]) == ("Manukau Institute of Technology and Unitec", "Unitec New Zealand", 2745)
    for name in ("Unitec New Zealand", "MIT", "all"):
        assert "separate rows" in warnings(["providers", "--provider", name], BOOK), name
    assert "separate rows" not in warnings(["providers", "--provider", "Otago Polytechnic"], BOOK)
    book = copy.deepcopy(BOOK)
    line = next(line for line in book["COM.19"] if line[2:3] == ["Unitec New Zealand"])
    line[5] = 1
    assert "also_named" not in rows(["providers", "--provider", "Unitec", "--level", "total"], book)[0]


def rows_that_add_up_are_not_called_overlapping() -> None:
    book = copy.deepcopy(BOOK)
    sums: dict[int, int] = {}
    polytechnics = [line for line in book["COM.20"] if line[1:2] == ["Polytechnics"]]
    for line in polytechnics:
        if line[2] != "Total":
            sums[line[3]] = sums.get(line[3], 0) + line[14]
    for line in polytechnics:
        if line[2] == "Total":
            line[14] = sums[line[3]] - 100  # a few students completed at two providers
    argv = ["providers", "--provider", "Unitec", "--level", "total"]
    assert "neither row includes the other" in warnings(argv, book), warnings(argv, book)
    for line in polytechnics:
        if line[2:4] == ["Total", 2025]:
            line[14] -= 2810  # as it would be if MIT were counted in both rows
    assert "neither row includes the other" not in warnings(argv, book)
    # The trimmed copy lacks most polytechnics, so its rows prove nothing.
    assert "does not say whether one row includes the other" in warnings(argv, BOOK)


def the_newest_year_is_indicative() -> None:
    argv = ["providers", "--level", "total", "--year"]
    assert "2025 are indicative" in warnings([*argv, "2025"], BOOK) and "indicative" not in warnings([*argv, "2024"], BOOK)


def filters_never_guess() -> None:
    fails(2, "unknown field", ["fields", "--field", "Law"], BOOK)
    fails(2, "unknown level", ["providers", "--level", "diploma"], BOOK)
    fails(2, "for 2025 only", ["providers", "--origin", "domestic", "--year", "2016"], BOOK)
    fails(2, "no year 2016", ["fields", "--year", "2016"], BOOK)
    fails(2, "not allowed with", ["providers", "--sector", "private", "--provider", "MIT"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    line = next(line for line in book["COM.20"] if line[2:4] == ["University of Auckland", 2025])
    line[9] = "S"
    found = {row["level"]: row for row in rows(["providers", "--provider", "University of Auckland"], book)}
    assert found["Bachelors degrees 7"]["value"] is None and "'S'" in found["Bachelors degrees 7"]["note"] and found["Total"]["value"] == 13295


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    book["COM.21"][2][3] = "Gender"
    fails(6, "is headed", ["providers"], book)
    book = copy.deepcopy(BOOK)
    book["COM.20"] = [line for line in book["COM.20"] if line[1:3] != ["Total", "Total"]]
    fails(6, "has no national total", ["providers"], book)


CHECKS = [
    *common_checks(["providers", "--level", "total"], BOOK, stale_on=date(2027, 11, 1)),
    published_figures_are_returned, provider_names_are_not_guessed, overlapping_rows_are_told, rows_that_add_up_are_not_called_overlapping, the_newest_year_is_indicative,
    filters_never_guess, one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
