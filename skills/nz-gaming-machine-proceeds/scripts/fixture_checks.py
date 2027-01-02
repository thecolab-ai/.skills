#!/usr/bin/env python3
"""Offline checks on trimmed lines (six areas, 2025 and 2026, two areas in 2019) of the March 2026 dashboard file."""
from __future__ import annotations

from datetime import date
from typing import Any

from offline import FIXTURES, ask, common_checks, fails, rows, warnings

FILE = (FIXTURES / "dashboard.csv").read_bytes()
LIVE = ["area", "--district", "Porirua"]


def check_live(found: list[dict[str, Any]]) -> None:
    row = found[0]
    assert row["area"] == "Porirua City" and row["proceeds_nzd"] > 500_000 and 0 < row["venues"] < row["machines"]


def figures(argv: list[str], file: bytes = FILE) -> list[tuple[Any, ...]]:
    return [(row["proceeds_nzd"], row["venues"], row["machines"]) for row in rows(argv, file)]


def swap(old: str, new: str) -> bytes:
    assert old.encode() in FILE, old
    return FILE.replace(old.encode(), new.encode())


def published_figures_are_returned() -> None:
    assert figures(["area", "--district", "Porirua"]) == [(3726088.91, 10, 154)]
    assert figures(["area", "--district", "Albert-Eden"]) == [(4396423.55, 9, 135)]
    assert rows(["area", "--district", "Porirua"], FILE)[0]["quarter_ended"] == "2026-03-31"
    assert ask(["area"], FILE)[1]["meta"]["newer_national_figures"].startswith("https://www.dia.govt.nz/")


def quarters_can_be_chosen() -> None:
    def ends(*extra: str) -> list[str]:
        return [row["quarter_ended"] for row in rows(["area", "--district", "Porirua", *extra], FILE)]

    assert ends("--year", "2025") == ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
    assert ends("--year", "2025", "--quarter", "sep") == ["2025-09-30"]
    assert ends("--quarter", "dec") == ["2025-12-31"]
    assert ends("--year", "2025-2026", "--quarter", "mar") == ["2025-03-31", "2026-03-31"]


def totals_say_they_were_added_up() -> None:
    row = rows(["area", "--district", "Auckland"], FILE)[0]
    assert "added up from the source's 2 rows" in row["note"] and row["area"] == "Auckland (all local boards)"
    assert row["proceeds_nzd"] == rows(["area", "--region", "Auckland"], FILE)[0]["proceeds_nzd"] > 4396423.55


def combined_districts_are_not_zero() -> None:
    kaikoura = rows(["area", "--district", "Kaikōura", "--year", "2019"], FILE)
    assert kaikoura[0]["venues"] and kaikoura[0]["note"] is None
    assert kaikoura[1]["venues"] is None and "not a zero. It is counted with Hurunui District" in kaikoura[1]["note"]
    hurunui = rows(["area", "--district", "Hurunui", "--year", "2019"], FILE)
    assert hurunui[0]["note"] is None and "includes Kaikoura District" in hurunui[1]["note"]
    assert "1 of the rows shown have no published figures" in warnings(["area", "--district", "Kaikoura"], FILE)


def one_bad_line_does_not_hide_the_rest() -> None:
    broken = swap("GMP,3726088.91,$", "GMP,n/a,$")
    row = rows(["area", "--district", "Porirua"], broken)[0]
    assert row["proceeds_nzd"] is None and row["venues"] == 10 and "'n/a'" in row["note"]
    total = rows(["area"], broken)[0]
    assert total["proceeds_nzd"] > 1_000_000 and "PARTIAL: New Zealand proceeds_nzd for 2026-03-31 leaves out Porirua City" in warnings(["area"], broken)
    odd = swap("GMP,3726088.91,$", "GMP,3726088.91,EUR")
    assert "PARTIAL: 1 source rows were unreadable" in warnings(["area", "--district", "Porirua"], odd)


def filters_never_guess() -> None:
    fails(2, "unknown district", ["area", "--district", "Atlantis"], FILE)
    fails(2, "unknown region", ["area", "--region", "Atlantis"], FILE)
    fails(2, "not allowed with", ["area", "--region", "Wellington", "--district", "Porirua"], FILE)


def the_missing_local_board_is_explained() -> None:
    for name in ("Great Barrier", "Aotea", "Aotea / Great Barrier"):
        fails(2, "no row for the Great Barrier", ["area", "--district", name], FILE)


def a_changed_layout_is_refused() -> None:
    fails(6, "is headed", ["area"], swap("Quarter,Year,", "Period,Year,"))
    fails(6, "proceeds, venues or machines are missing", ["area"], swap(",EGMs,", ",Machines,"))


CHECKS = [
    *common_checks(["area", "--district", "Porirua"], FILE, stale_on=date(2026, 12, 1)),
    published_figures_are_returned, quarters_can_be_chosen, totals_say_they_were_added_up, combined_districts_are_not_zero,
    one_bad_line_does_not_hide_the_rest, filters_never_guess, the_missing_local_board_is_explained, a_changed_layout_is_refused,
]
