#!/usr/bin/env python3
"""Offline checks on a trimmed copy (June 2025 to June 2026, a few areas) of the June 2026 prior participation workbook."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from offline import ask, common_checks, fails, fixture, rows, warnings

BOOK = fixture("workbook.json")
LIVE = ["area", "--district", "Hamilton"]


def check_live(found: list[dict[str, Any]]) -> None:
    row = found[0]
    assert row["area"] == "Hamilton City" and 80 < row["rate_percent"] <= 100
    assert row["attended"] + row["did_not_attend"] + row["unknown"] == row["total"] > 1000


def figures(argv: list[str], book: Any = BOOK) -> list[list[Any]]:
    return [[row[name] for name in ("rate_percent", "attended", "did_not_attend", "unknown", "total")] for row in rows(argv, book)]


def published_figures_are_returned() -> None:
    assert figures(["area"]) == [[97, 56889, 1745, 938, 59572]]
    assert figures(["area", "--district", "Hamilton"]) == [[97.1, 2268, 69, 15, 2352]]
    assert figures(["area", "--district", "Rodney"]) == [[97.9, 933, 20, 11, 964]]
    assert figures(["area", "--district", "Auckland", "--ethnicity", "maori"]) == [[93.1, 3256, 242, 91, 3589]]
    assert figures(["breakdown", "--by", "gender", "--ethnicity", "Māori", "--group", "female"]) == [[94.7, 7371, 411, 183, 7965]]
    assert figures(["breakdown", "--by", "equity-band", "--group", "most"]) == [[93.1, 4803, 358, 207, 5368]]


def years_do_not_overlap_unless_asked() -> None:
    def ends(*extra: str) -> list[str]:
        return [row["year_ended"] for row in rows(["area", *extra], BOOK)]

    assert ends("--year", "all") == ["2025-06-30", "2026-06-30"]
    assert ends("--year", "2025", "--quarter", "dec") == ["2025-12-31"]
    assert ends("--year", "all", "--quarter", "all") == ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"]
    assert "overlap" in ask(["area", "--year", "all", "--quarter", "all"], BOOK)[1]["meta"]["basis"]
    assert "overlap" not in ask(["area", "--year", "all"], BOOK)[1]["meta"]["basis"]


def withheld_figures_are_not_zero() -> None:
    argv = ["area", "--district", "Chatham Islands", "--ethnicity", "asian"]
    row = rows(argv, BOOK)[0]
    assert row["rate_percent"] is None and row["total"] is None and "withheld" in row["note"]
    assert "1 of the rows shown lack" in warnings(argv, BOOK)


def one_hidden_count_is_checked_against_the_total() -> None:
    def hide(attended: int) -> Any:
        book = copy.deepcopy(BOOK)
        for row in book["PPN4"]:
            if row[1:4] == ["Waikato Region", "Total", "Pacific"]:
                row[-1] = {"Attended": attended, "Did not attend": 0, "Unknown": "n", "Total": 11}.get(row[0], 100)
        return book

    argv = ["area", "--region", "Waikato", "--ethnicity", "Pacific"]
    row = rows(argv, hide(11))[0]  # as the West Coast in June 2019
    assert row["unknown"] is None and row["note"].endswith("already add up to the total, so none"), row
    assert "withheld" in rows(argv, hide(8))[0]["note"]


def overlaps_are_explained() -> None:
    assert "every ethnic group" in ask(["area", "--ethnicity", "all"], BOOK)[1]["meta"]["basis"]
    assert "don't add both" in ask(["area", "--district", "all"], BOOK)[1]["meta"]["basis"]


def filters_never_guess() -> None:
    fails(2, "unknown district", ["area", "--district", "Atlantis"], BOOK)
    fails(2, "unknown region", ["area", "--region", "Atlantis"], BOOK)
    fails(2, "unknown ethnicity", ["area", "--ethnicity", "Martian"], BOOK)
    fails(2, "unknown equity-group", ["breakdown", "--by", "equity-group", "--group", "decile 1"], BOOK)
    fails(2, "covers", ["area", "--year", "2018", "--quarter", "mar"], BOOK)


def one_odd_cell_does_not_hide_the_rest() -> None:
    book = copy.deepcopy(BOOK)
    row = next(row for row in book["PPN5"] if row[:3] == ["Unknown", "Hamilton City", "Total"])
    row[-1] = None
    found = rows(["area", "--district", "Hamilton"], book)[0]
    assert found["attended"] == 2268 and found["unknown"] is None and found["note"].startswith("unknown: left blank")


def a_changed_layout_is_refused() -> None:
    book = copy.deepcopy(BOOK)
    book["PPN5"][2][1] = "Gender"
    fails(6, "is headed", ["area"], book)
    book = copy.deepcopy(BOOK)
    book["PPN4"] = [row for row in book["PPN4"] if row[:1] != ["Unknown"]]
    fails(6, "no complete national total", ["area"], book)


CHECKS = [
    *common_checks(["area"], BOOK, stale_on=date(2027, 4, 1)),
    published_figures_are_returned, years_do_not_overlap_unless_asked, withheld_figures_are_not_zero,
    one_hidden_count_is_checked_against_the_total, overlaps_are_explained, filters_never_guess, one_odd_cell_does_not_hide_the_rest, a_changed_layout_is_refused,
]
