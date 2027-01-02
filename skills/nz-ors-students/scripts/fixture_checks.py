#!/usr/bin/env python3
"""Offline checks on a trimmed copy of the Ministry of Education's 2025 ORS workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import ask, common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["students", "--district", "Far North"]


def check_live(found: list[dict[str, Any]]) -> None:
    assert {"High Need", "Very High Need", "Total"} <= {row["level_of_need"] for row in found}
    assert all(isinstance(row["value"], int) for row in found)


def values(argv: list[str], book: Any = BOOK) -> dict[tuple[Any, ...], Any]:
    return {tuple(v for k, v in row.items() if k not in ("value", "unit", "note", "area_type")): row["value"] for row in rows(argv, book)}


def published_figures_are_returned() -> None:
    assert values(["students", "--district", "Far North"]) == {
        ("Far North District", 2025, "High Need"): 129, ("Far North District", 2025, "Very High Need"): 26, ("Far North District", 2025, "Total"): 155,
    }
    assert values(["students", "--need", "total"]) == {("New Zealand", 2025, "Total"): 12129}
    assert values(["students", "--region", "Waikato region", "--need", "total", "--year", "2024-2025"]) == {
        ("Waikato Region", 2024, "Total"): 1118, ("Waikato Region", 2025, "Total"): 1193,
    }
    assert values(["breakdown", "--by", "ethnicity", "--group", "maori", "--need", "total"]) == {("Māori", 2025, "Total"): 3359}


def names_resolve_without_guessing() -> None:
    for asked, label in (("hamilton", "Hamilton City"), ("Whanganui", "Wanganui District"), ("Howick local board", "Auckland- Howick"), ("Auckland", "Auckland Region"), ("Waikato", "Waikato District")):
        assert rows(["students", "--district", asked], BOOK)[0]["area"] == label
    fails(2, "Similar names: Central Hawke's Bay District", ["students", "--district", "Hawkes Bay"], BOOK)
    fails(2, "Similar names: Upper Hutt City; Lower Hutt City", ["students", "--district", "Hutt"], BOOK)
    fails(2, "Choose from", ["students", "--district", "Sydney"], BOOK)
    fails(2, "empty value", ["students", "--district", " "], BOOK)
    fails(2, "not allowed with", ["students", "--district", "Hamilton", "--region", "Waikato"], BOOK)
    assert len({row["area"] for row in rows(["students", "--district", "all"], BOOK)}) == 11


def extension_gaps_are_not_zero() -> None:
    assert values(["students", "--need", "extension", "--district", "Far North", "--year", "2010-2010"]) == {("Far North District", 2010, "Extension"): 7}
    gap = rows(["students", "--need", "extension"], BOOK)[0]
    assert gap["value"] is None and "not applicable" in gap["note"] and "not a zero" in gap["note"]
    assert "no published value" in warnings(["students", "--need", "extension"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book["Territorial Authority"] if row[:1] == ["Far North District"])
    after = book["Territorial Authority"].index(row)
    book["Territorial Authority"][after + 1][22] = "s"
    found = {r["level_of_need"]: r for r in rows(["students", "--district", "Far North"], book)}
    assert found["High Need"]["value"] is None and "'s'" in found["High Need"]["note"] and found["Total"]["value"] == 155


def edited(area: str, **cells: Any) -> Any:
    """The workbook with some 2025 cells of one district changed."""
    book, name = copy.deepcopy(BOOK), None
    for row in book["Territorial Authority"][3:]:
        name = (row[:1] or [None])[0] or name
        need = row[1].split()[0].lower() if len(row) > 1 and row[1] else ""
        if name == area and need in cells:
            row += [None] * (23 - len(row))
            row[22] = cells[need]
    return book


def a_blank_is_explained_by_the_other_levels() -> None:
    # As Kaikoura District in 2025: High Need 2, Very High Need blank, Total 2.
    found = {row["level_of_need"]: row for row in rows(["students", "--district", "Far North"], edited("Far North District", very=None, total=129))}
    assert found["Very High Need"]["value"] is None and "none were counted" in found["Very High Need"]["note"], found
    # As Chatham Islands Territory: every level blank.
    note = rows(["students", "--district", "Far North"], edited("Far North District", high=None, very=None, total=None))[-1]["note"]
    assert "most likely means none" in note, note
    found = {row["level_of_need"]: row for row in rows(["students", "--district", "Far North"], edited("Far North District", very=None))}
    assert "not a zero" in found["Very High Need"]["note"]


def levels_that_do_not_add_up_are_flagged() -> None:
    # As Auckland- Whau in 2025: a stray Extension 51 beside 230 + 56 = 286.
    book = edited("Far North District", extension=51)
    for argv in (["students", "--district", "Far North"], ["students", "--district", "Far North", "--need", "extension"]):
        assert "levels of need add to 206, but its Total is 155. Leaving out Extension (51) fits" in warnings(argv, book)
    assert "DOUBTFUL" not in warnings(["students", "--district", "all", "--year", "2020-2025"], BOOK)


def an_empty_new_column_is_not_the_latest_year() -> None:
    book = copy.deepcopy(BOOK)
    for sheet in book.values():
        sheet[2].append(2026)
    code, payload, _ = ask(["students"], book)
    assert code == 0 and payload["meta"]["latest_data"] == "2025-07-01" and payload["results"][-1]["value"] == 12129


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    book["Student Gender"][4][1] = "Moderate Need"
    fails(6, "unknown level of need", ["students"], book)
    book = copy.deepcopy(BOOK)
    del book["Regional Council"]
    fails(6, "'Regional Council' is missing", ["students"], book)


CHECKS = [
    *common_checks(["students", "--district", "Far North"], BOOK, stale_on=date(2027, 1, 15)),
    published_figures_are_returned, names_resolve_without_guessing, extension_gaps_are_not_zero,
    one_odd_cell_does_not_hide_the_rest, a_blank_is_explained_by_the_other_levels,
    levels_that_do_not_add_up_are_flagged, an_empty_new_column_is_not_the_latest_year, a_changed_layout_is_refused,
]
