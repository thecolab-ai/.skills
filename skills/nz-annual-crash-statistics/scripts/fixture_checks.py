#!/usr/bin/env python3
"""Offline checks on a trimmed copy of the 2024 Annual Crash Statement: every Easter 2024 area, a few areas otherwise."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from cli import FIELDS
from offline import ask, common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["holidays", "--region", "Auckland", "--holiday", "Easter"]


def check_live(found: list[dict[str, Any]]) -> None:
    row = found[0]
    assert row["region"] == "Auckland" and row["holiday"] == "Easter" and row["minor"] > 0
    assert row["death_or_serious_injury"] == row["fatal"] + row["serious"]


def counts(argv: list[str], book: Any = BOOK) -> list[list[Any]]:
    return [[row[name] for name in FIELDS[row["unit"]]] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert counts(["holidays", "--holiday", "Easter"]) == [[4, 31, 27, 85]]
    assert counts(["holidays", "--region", "Auckland", "--holiday", "christmas"]) == [[2, 9, 7, 41]]
    assert counts(["holidays", "--district", "Auckland", "--holiday", "new year"]) == [[2, 9, 7, 42]]
    assert len(counts(["holidays"])) == 5
    assert counts(["casualties", "--mode", "cycling", "--age", "17"]) == [[0, 14, 14, 40]]
    assert rows(["casualties", "--mode", "cyclist", "--age", "17"], BOOK)[0]["age"] == "15-19"
    assert counts(["crashes", "--region", "Waikato", "--time-of-week", "weekend"]) == [[18, 102, 84, 368]]


def national_totals_say_they_were_added_up() -> None:
    crash, people = rows(["crashes"], BOOK)[0], rows(["casualties"], BOOK)[0]
    assert (crash["fatal"], crash["minor"], people["killed"]) == (250, 8292, 292)
    assert "added up" in crash["note"] and "added up" in people["note"]


def crashes_and_people_are_not_confused() -> None:
    assert rows(["crashes"], BOOK)[0]["unit"] == "crashes" and "Counts are crashes" in ask(["crashes"], BOOK)[1]["meta"]["basis"]
    assert rows(["casualties"], BOOK)[0]["unit"] == "people" and "Counts are people" in ask(["casualties"], BOOK)[1]["meta"]["basis"]
    assert "unknown age" in ask(["casualties", "--age", "all"], BOOK)[1]["meta"]["basis"]


def a_missing_row_is_none_only_when_the_rest_add_up() -> None:
    argv = ["holidays", "--district", "Ashburton", "--holiday"]
    everything = rows(["holidays", "--district", "all", "--holiday", "easter"], BOOK)
    empty = [row for row in everything if row["note"]]
    assert empty and all(row["fatal"] == row["minor"] == 0 and "add up to the national figure" in row["note"] for row in empty)
    book = copy.deepcopy(BOOK)
    book["TA Holidays"] = [row for row in book["TA Holidays"] if row[1:3] != ["Ashburton", "Easter"]]
    row = rows([*argv, "Easter"], book)[0]
    assert row["fatal"] is None and "not a zero" in row["note"], row


def a_missing_whole_year_row_is_checked_too() -> None:
    book = copy.deepcopy(BOOK)
    argv = ["crashes", "--district", "Chatham Islands Territory", "--year", "2024"]
    book["TA"].append([2021, "Chatham Islands Territory", 0, 1, 1, 1])
    row = rows(argv, book)[0]  # the trimmed sheet lacks most districts, so nothing can be said
    assert row["fatal"] is None and "not a zero" in row["note"], row
    whole, listed = ([sum(column) for column in zip(*(line[2:] for line in book[sheet][1:] if line[0] == 2024))] for sheet in ("National Road type", "TA"))
    book["TA"].append([2024, "Everywhere else", *(a - b for a, b in zip(whole, listed))])
    row = rows(argv, book)[0]
    assert [row[name] for name in FIELDS["crashes"]] == [0, 0, 0, 0] and "none were recorded" in row["note"], row


def matariki_starts_in_2022() -> None:
    assert rows(["holidays", "--holiday", "matariki", "--year", "2021"], BOOK) == []
    assert "No such holiday period in the source: Matariki 2021" in warnings(["holidays", "--holiday", "matariki", "--year", "2021"], BOOK)
    assert len(rows(["holidays", "--holiday", "matariki", "--year", "all"], BOOK)) == 3


def filters_never_guess() -> None:
    fails(2, "unknown region", ["holidays", "--region", "Atlantis"], BOOK)
    fails(2, "unknown holiday", ["holidays", "--holiday", "Anzac"], BOOK)
    fails(2, "unknown road type", ["crashes", "--road-type", "gravel"], BOOK)
    fails(2, "unknown age", ["casualties", "--age", "teen"], BOOK)
    fails(2, "unknown mode", ["casualties", "--mode", "hovercraft"], BOOK)
    fails(2, "no table combining", ["casualties", "--mode", "car", "--age", "17", "--gender", "male"], BOOK)
    fails(2, "no table combining", ["crashes", "--region", "Waikato", "--road-type", "motorway", "--time-of-week", "all"], BOOK)


def odd_rows_do_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    book["National Holidays"][-1][2] = "TBC"
    book["National Holidays"].append(["Note: provisional"])
    found = rows(["holidays"], book)
    assert len(found) == 5 and sum(row["fatal"] is None and "'TBC'" in (row["note"] or "") for row in found) == 1
    assert "PARTIAL: 1 source rows" in warnings(["holidays"], book)


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    head = book["Region"][0]
    head[2], head[3] = head[3], head[2]
    fails(6, "is headed", ["holidays"], book)


CHECKS = [
    *common_checks(["holidays", "--holiday", "Easter"], BOOK, stale_on=date(2027, 6, 1)),
    published_figures_are_returned, national_totals_say_they_were_added_up, crashes_and_people_are_not_confused,
    a_missing_row_is_none_only_when_the_rest_add_up, a_missing_whole_year_row_is_checked_too, matariki_starts_in_2022,
    filters_never_guess, odd_rows_do_not_hide_the_rest, a_changed_layout_is_refused,
]
