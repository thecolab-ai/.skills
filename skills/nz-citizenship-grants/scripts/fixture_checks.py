#!/usr/bin/env python3
"""Offline checks on a trimmed copy (ten years, a few countries) of the 2025 citizenship file."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["country", "India"]


def check_live(found: list[dict[str, Any]]) -> None:
    assert found[-1]["country_of_birth"] == "India" and found[-1]["value"] > 1000


def pairs(argv: list[str], book: Any = BOOK) -> list[tuple[str, int, Any]]:
    return [(row["country_of_birth"], row["year"], row["value"]) for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert pairs(["country", "India"]) == [("India", 2025, 5896)]
    assert pairs(["country", "uk", "--year", "2024-2025"]) == [("United Kingdom", 2024, 4603), ("United Kingdom", 2025, 5955)]
    assert pairs(["total", "--year", "2023-2025"]) == [("all countries", 2023, 36422), ("all countries", 2024, 39916), ("all countries", 2025, 51632)]
    assert pairs(["top", "--limit", "2"]) == [("United Kingdom", 2025, 5955), ("India", 2025, 5896)]
    assert "PARTIAL" in warnings(["top", "--limit", "2"], BOOK)


def a_renamed_country_is_not_reported_as_none() -> None:
    assert pairs(["country", "Iran"]) == [("Iran (aggregated)", 2025, 302), ("Iran", 2025, 0)]
    said = warnings(["country", "Iran"], BOOK)
    assert "never the sum" in said and "Iran (Islamic Republic of)" in said
    assert pairs(["country", "Burma"]) == [("Myanmar (aggregated)", 2025, 308), ("Burma", 2025, 2)]
    assert pairs(["country", "China"])[0] == ("China (including Hong Kong and Macau)", 2025, 3789)


def a_dot_means_none() -> None:
    row = rows(["country", "Guinea"], BOOK)[0]
    assert row["value"] == 0 and "'.'" in row["note"]


def names_resolve_without_guessing() -> None:
    assert pairs(["country", "South Korea"])[0][0] == "Republic of Korea"
    fails(2, "Similar names: Democratic People's Republic of Korea; Korea, Democratic People's Republic of; Republic of Korea", ["country", "Korea"], BOOK)
    fails(2, "unknown country", ["country", "Atlantis"], BOOK)
    fails(2, "unknown country", ["country", "Total"], BOOK)
    fails(2, "one --year", ["top", "--year", "2020-2025"], BOOK)
    assert [row["country_of_birth"] for row in rows(["countries", "--match", "guinea"], BOOK)] == ["Guinea", "Papua New Guinea"]
    assert rows(["countries", "--match", "atlantis"], BOOK) == []


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    india = next(row for row in book["Data"] if row[1:2] == ["India"])
    india[-1] = "tbc"
    found = rows(["country", "India", "--year", "2024-2025"], book)
    assert found[0]["value"] and found[1]["value"] is None and "'tbc'" in found[1]["note"] and "no published value" in warnings(["country", "India"], book)


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    book["Data"][1][0] = "Provisional data"
    fails(6, "unknown row type", ["total"], book)
    book = copy.deepcopy(BOOK)
    book["Data"] = [row for row in book["Data"] if row[1:2] != ["Total"]]
    fails(6, "no years, countries or Total", ["total"], book)


CHECKS = [
    *common_checks(["country", "India"], BOOK, stale_on=date(2027, 4, 1)),
    published_figures_are_returned, a_renamed_country_is_not_reported_as_none, a_dot_means_none, names_resolve_without_guessing,
    one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
