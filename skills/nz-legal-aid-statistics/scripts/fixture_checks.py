#!/usr/bin/env python3
"""Offline checks on a trimmed copy (every year, a few regions) of the 2025 legal aid workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import SEARCH, ask, common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["grants", "--region", "Auckland", "--type", "criminal"]
REGIONS = "2.Grants by region"


def check_live(found: list[dict[str, Any]]) -> None:
    assert found[0]["area"] == "Auckland" and found[0]["value"] > 1000 and found[0]["unit"] == "grants"


def values(argv: list[str], book: Any = BOOK) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert values(["grants"]) == [63647, 22274, 2423, 290, 88634]
    assert values(["grants", "--region", "auckland"]) == [17218, 6101, 1233, 125]
    assert values(["spending"]) == [174554901.99, 75875919.9, 14578705.2, 23342118.73, 288351645.82]
    assert {row["unit"] for row in rows(["spending"], BOOK)} == {"NZD"}
    assert values(["breakdown", "--by", "gender", "--type", "criminal"]) == [8394, 36716, 2, 18535, 63647]
    assert values(["breakdown", "--by", "age", "--group", "19 to 29", "--type", "family"]) == [5189]


def years_are_june_years() -> None:
    for year in ("2024", "2023/24", "2023-24", "2023/2024"):
        found = rows(["grants", "--type", "criminal", "--year", year], BOOK)
        assert [(row["year_ended_june"], row["value"]) for row in found] == [(2024, 59594)], year
    assert len(values(["grants", "--type", "total", "--year", "2016-2025"])) == 10
    fails(2, "not one financial year", ["grants", "--year", "2020-25"], BOOK)


def spending_cites_its_own_table() -> None:
    meta = ask(["spending"], BOOK)[1]["meta"]
    assert meta["source_url"].endswith(SEARCH[1]["url_slug"]) and "Duty Lawyer" in meta["basis"]


def regions_are_explained() -> None:
    assert "where the lawyer is based" in ask(["grants", "--region", "auckland"], BOOK)[1]["meta"]["basis"]
    assert values(["grants", "--region", "west coast", "--type", "civil"]) == [0]
    every = rows(["grants", "--region", "all", "--type", "criminal"], BOOK)
    assert [row["area"] for row in every] == ["Auckland", "Hawke's Bay", "West Coast", "No Region"]
    fails(2, "Choose from: Auckland", ["grants", "--region", "Tasman"], BOOK)
    fails(2, "Choose from: Auckland", ["grants", "--region", "Total"], BOOK)
    fails(2, "no regional total", ["grants", "--region", "auckland", "--type", "total"], BOOK)
    fails(2, "Choose from", ["breakdown", "--by", "age", "--group", "teens"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book[REGIONS] if row[:1] == ["Auckland"])
    row[9], row[10] = "-", "n/a yet"
    found = rows(["grants", "--region", "auckland", "--year", "2023-2025"], book)
    assert [row["value"] for row in found[:3]] == [14107, None, None] and found[3]["value"] == 4762
    assert "no information" in found[1]["note"] and "n/a yet" in found[2]["note"]
    assert "2 " in warnings(["grants", "--region", "auckland", "--year", "2023-2025"], book)


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    title = next(row for row in book[REGIONS] if row and "civil" in str(row[0]))
    title[0] = title[0].replace("civil", "other")
    fails(6, "cannot tell the type", ["grants"], book)
    book = copy.deepcopy(BOOK)
    book[REGIONS] = [row for row in book[REGIONS] if row[:1] != ["Total"]]
    fails(6, "source schema changed", ["grants"], book)


CHECKS = [
    *common_checks(["grants"], BOOK, stale_on=date(2026, 11, 1)),
    published_figures_are_returned, years_are_june_years, spending_cites_its_own_table, regions_are_explained,
    one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
