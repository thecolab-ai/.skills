#!/usr/bin/env python3
"""Offline checks on trimmed copies (2022 to 2026, a few areas) of the 2026 student and school workbooks."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from figurenz import SkillError
from offline import SEARCH, ask, common_checks, fails, fixture, rows, warnings

STUDENTS, SCHOOLS = fixture("workbook.json"), fixture("schools.json")
LIVE = ["area", "--district", "Hamilton"]


def both(url: str) -> Any:
    return SCHOOLS if SEARCH[1]["url_slug"] in url else STUDENTS


def check_live(found: list[dict[str, Any]]) -> None:
    students, schools = found
    assert students["area"] == "Hamilton City" and students["unit"] == "students" and students["value"] > 20000
    assert schools["unit"] == "schools" and 30 < schools["value"] < 100


def values(argv: list[str], book: Any = both) -> list[Any]:
    return [row["value"] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert values(["area"]) == [855061, 2548]
    assert values(["area", "--district", "Hamilton", "--year", "2024-2026"]) == [35859, 36412, 36440, 60, 60, 60]
    assert values(["area", "--district", "Rodney", "--count", "schools"]) == [32]
    assert values(["breakdown", "--by", "equity-band", "--group", "most"]) == [60866, 360]
    assert values(["breakdown", "--by", "year-level", "--group", "Year 1"]) == [61456]
    assert values(["breakdown", "--by", "authority", "--group", "charter", "--count", "schools"]) == [17]
    assert "MELAA" in [row["ethnicity"] for row in rows(["breakdown", "--by", "ethnicity"], both)]


def both_tables_are_cited() -> None:
    meta = ask(["area"], both)[1]["meta"]
    assert meta["source_url"].endswith(SEARCH[0]["url_slug"]) and meta["schools_source_url"].endswith(SEARCH[1]["url_slug"])
    assert meta["schools_retrieved_at"] and meta["schools_edition"] == SEARCH[1]["dataset"]["name"]
    assert ask(["area", "--count", "schools"], both)[1]["meta"]["source_url"].endswith(SEARCH[1]["url_slug"])


def one_table_down_gives_a_marked_half_answer() -> None:
    def half(url: str) -> Any:
        return SkillError(5, "network error: HTTP 503") if SEARCH[1]["url_slug"] in url else STUDENTS

    found = rows(["area"], half)
    assert [row["unit"] for row in found] == ["students"] and "PARTIAL: no schools here" in warnings(["area"], half)
    fails(5, "503", ["area", "--count", "schools"], half)


def auckland_is_explained() -> None:
    assert values(["area", "--region", "Auckland"]) == values(["area", "--district", "Auckland"]) == [299180, 563]
    assert "don't add both" in ask(["area", "--district", "all"], both)[1]["meta"]["basis"]
    assert {row["area_type"] for row in rows(["area", "--district", "all"], both)} == {"district", "Auckland local board"}


def filters_never_guess() -> None:
    fails(2, "unknown district", ["area", "--district", "Atlantis"], both)
    fails(2, "unknown region", ["area", "--region", "Atlantis"], both)
    fails(2, "only students by age", ["breakdown", "--by", "age", "--count", "schools"], both)
    fails(2, "unknown year-level", ["breakdown", "--by", "year-level", "--group", "Year 20"], both)
    assert values(["area", "--region", "Chatham Islands"]) == [76, 3]


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(STUDENTS)
    row = next(row for row in book["Regional Council"] if row[:1] == ["Waikato Region"])
    row[-1] = "np"
    found = rows(["area", "--region", "Waikato", "--count", "students", "--year", "2025-2026"], book)
    assert found[0]["value"] and found[1]["value"] is None and "'np'" in found[1]["note"]


def a_group_or_year_in_one_table_is_still_answered() -> None:
    argv = ["breakdown", "--by", "sector", "--group", "Not Applicable"]
    assert values(argv) == [964] and "PARTIAL: no schools here (unknown sector" in warnings(argv, both)
    argv = ["breakdown", "--by", "equity-band", "--group", "most", "--year", "2022"]
    code, payload, _ = ask(argv, both)
    assert code == 0 and [(row["unit"], row["value"]) for row in payload["results"]] == [("schools", 345)], payload
    assert payload["meta"]["source_url"].endswith(SEARCH[1]["url_slug"]) and "PARTIAL: no students here (no year 2022" in payload["meta"]["warnings"][0]
    fails(2, "unknown sector", ["breakdown", "--by", "sector", "--group", "Unheard of"], both)


def a_blank_that_means_none_says_so() -> None:
    argv = ["breakdown", "--by", "authority", "--group", "charter", "--year", "2024"]
    students, schools = rows(argv, both)
    assert schools["value"] == 0 and students["value"] is None and "none were counted" in students["note"] and "not a zero" not in students["note"]
    book = copy.deepcopy(STUDENTS)
    next(row for row in book["Authority"] if row[:1] == ["State: Integrated"])[-3] = None
    assert "not a zero" in rows([*argv, "--count", "students"], book)[0]["note"]


def an_incomplete_ethnicity_year_is_flagged() -> None:
    argv = ["breakdown", "--by", "ethnicity", "--group", "maori"]
    assert "INCOMPLETE" not in warnings(argv, STUDENTS)
    book = copy.deepcopy(STUDENTS)
    for row in book["Ethnic Group Total Response"]:
        if row and isinstance(row[-1], int) and row[-1] > 10000:
            row[-1] = row[-1] // 2 if row[-1] != 2026 else 2026
    assert "INCOMPLETE: in 2026" in warnings(argv, book)


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(STUDENTS)
    book["Age"] = [row for row in book["Age"] if row[:1] != ["Total"]]
    fails(6, "has no Total", ["area", "--count", "students"], book)


CHECKS = [
    *common_checks(["area", "--count", "students"], STUDENTS, stale_on=date(2028, 1, 1)),
    published_figures_are_returned, both_tables_are_cited, one_table_down_gives_a_marked_half_answer, auckland_is_explained,
    filters_never_guess, one_odd_cell_does_not_hide_the_rest, a_group_or_year_in_one_table_is_still_answered,
    a_blank_that_means_none_says_so, an_incomplete_ethnicity_year_is_flagged, a_changed_layout_is_refused,
]
