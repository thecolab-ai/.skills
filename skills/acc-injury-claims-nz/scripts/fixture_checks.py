#!/usr/bin/env python3
"""Offline checks on a trimmed copy of ACC's July 2026 sport workbook."""
from __future__ import annotations

import contextlib
import copy
import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import accdata
import cli
from fixture_workbook import build
from support import SkillError
from workbook import Workbook

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SPORT = json.loads((FIXTURES / "sport.json").read_text(encoding="utf-8"))
PACKAGES = json.loads((FIXTURES / "packages.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 22)


def ask(argv: list[str], book: Any = None, packages: Any = None, today: date = TODAY) -> tuple[int, dict[str, Any]]:
    """Run the real CLI with data.govt.nz replaced by fixtures."""
    book = SPORT if book is None else book
    packages = PACKAGES if packages is None else packages

    def fake_fetch(url: str, host: str, *, max_bytes: int | None = None) -> bytes:
        for reply in (packages, book):
            if isinstance(reply, SkillError):
                raise reply
        if "package_search" in url:
            return json.dumps({"success": True, "result": {"results": packages}}).encode()
        if "package_show" in url:
            return json.dumps({"success": True, "result": next(p for p in packages if p["id"] in url)}).encode()
        return book if isinstance(book, bytes) else build(book)

    saved = accdata.fetch, cli.current_date
    accdata.fetch, cli.current_date = fake_fetch, lambda: today
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        accdata.fetch, cli.current_date = saved
    return code, json.loads(out.getvalue())


def fails(code: int, text: str, argv: list[str], book: Any = None, packages: Any = None) -> None:
    got, payload = ask(argv, book, packages)
    assert got == code and payload["results"] == [], (got, payload)
    assert text in payload["error"]["message"], payload["error"]


def edited(old: object, new: object, sheet: str = "New claims by years") -> dict[str, Any]:
    """Replace the first cell equal to old on one sheet."""
    book = copy.deepcopy(SPORT)
    for row in book[sheet]:
        if old in row:
            row[row.index(old)] = new
            return book
    raise AssertionError(f"{old!r} is not on {sheet}")


def counts_and_costs() -> None:
    code, payload = ask(["sport", "netball", "--year", "2025/26"])
    assert code == 0 and [(r["measure"], r["value"]) for r in payload["results"]] == [("new claims", 25161), ("active claims", 31663), ("active claim costs", 50852661.34)]
    assert [r["unit"] for r in payload["results"]] == ["claims (count)", "claims (count)", "NZ dollars, excluding GST"]
    meta = payload["meta"]
    assert meta["latest_data"] == "year ended 2026-06-30" and meta["extracted_on"] == "2026-07-15"
    assert "Attribution 3.0" in meta["licence"] and "accepted ACC claims" in meta["population"] and "warnings" not in meta
    _, payload = ask(["claims", "--topic", "sport"])
    assert [(r["financial_year"], r["value"]) for r in payload["results"]] == [("2024/25", 492197), ("2025/26", 509580)]
    _, payload = ask(["datasets"])
    assert len(payload["results"]) == 6


def suppressed_and_blank_cells() -> None:
    _, payload = ask(["claims", "--topic", "sport", "--by", "gender", "--across", "region"])
    cells = {(r["gender"], r["region"]): r for r in payload["results"]}
    assert cells["Female", "Taranaki"]["value"] is None and cells["Female", "Taranaki"]["status"] == "suppressed by ACC (..)"
    assert cells["Another Gender", "Northland"]["status"] == "suppressed by ACC (<4)"
    assert cells["Another Gender", "Gisborne"]["value"] is None and "not a zero" in cells["Another Gender", "Gisborne"]["status"]
    assert len(cells) == 4 * 17 == payload["meta"]["rows_matched"]
    # A yearly total with a hidden part is unknown, not smaller. Hide a cell in both tables it could come from.
    book = edited(203, "<4")
    book["New claims by years"] = [[".." if value == 9103 else value for value in row] for row in book["New claims by years"]]
    _, payload = ask(["claims", "--topic", "sport", "--year", "latest"], book)
    row = payload["results"][0]
    assert row["value"] is None and row["at_least"] > 0 and row["status"].startswith("unknown")


def each_year_uses_the_table_that_is_whole() -> None:
    """Regression: the table with fewest hidden cells over all years was used even for a year it had a hidden cell in."""
    book = copy.deepcopy(SPORT)
    _, whole = ask(["claims", "--topic", "sport"])
    tables = {t.by: t for t in accdata.read_tables(Workbook(build(book)), "sport") if (t.measure, t.across) == ("new claims", "year") and t.by in ("gender", "age")}

    def hide(by: str, financial_year: str, count: int) -> None:
        table = tables[by]
        column = next(c for c, label in table.columns.items() if label == financial_year)
        for label, values in table.rows[:count]:
            values[column] = ".."

    # The trimmed fixture keeps two age rows; make them add up to the year's total, as ACC's full table does.
    ages, column = dict(tables["age"].rows), next(c for c, label in tables["age"].columns.items() if label == "2024/25")
    ages["75 Years or older"][column] = whole["results"][0]["value"] - ages["Unknown"][column]
    hide("gender", "2024/25", 2)
    hide("age", "2025/26", 1)
    rows = cli.yearly_totals(list(tables.values()), "sport", "new claims", None)
    assert [(r["financial_year"], r["value"]) for r in rows] == [(r["financial_year"], r["value"]) for r in whole["results"]], rows
    assert ["by age" in r["worked_out_from"] for r in rows] == [True, False], rows
    latest = cli.yearly_totals(list(tables.values()), "sport", "new claims", "latest")
    assert latest == rows[-1:], latest
    # A year that only one of the two tables has is still listed.
    for by, financial_year in (("gender", "2024/25"), ("age", "2025/26")):
        tables[by].columns = {c: label for c, label in tables[by].columns.items() if label != financial_year}
    assert [r["financial_year"] for r in cli.yearly_totals(list(tables.values()), "sport", "new claims", None)] == ["2024/25", "2025/26"]


def region_cost_table_is_refused() -> None:
    for extra in (["--by", "gender", "--across", "region"], ["--by", "sport", "--across", "region"], ["--table", "80"]):
        fails(7, "wrong region", ["costs", "--topic", "sport", *extra])
    _, payload = ask(["costs", "--topic", "sport", "--by", "region", "--row", "west coast", "--year", "latest"])
    assert round(payload["results"][0]["value"]) == 7345128
    # The same fault in another workbook is found by comparing with the yearly table.
    tables = accdata.read_tables(Workbook(build(SPORT)), "sport")
    assert not accdata.region_costs_agree(tables)


def changed_files_fail() -> None:
    argv = ["claims", "--topic", "sport"]
    fails(6, "unknown heading", argv, edited("Client gender", "Client sex"))
    fails(6, "year columns", argv, edited("2025/26", "FY26"))
    fails(6, "unexpected cell", argv, edited(203, "n/a"))
    title = SPORT["New claims by years"][2][1]
    fails(6, "title disagree", argv, edited(title, title.replace("Number of new", "Cost of new")))
    fails(6, "not all there", argv, {k: v for k, v in SPORT.items() if k != "Active claims by years"})
    fails(6, "something else", ["claims", "--topic", "falls"])
    fails(6, "not an .xlsx", argv, b"<html>Incapsula</html>")
    broken = copy.deepcopy(PACKAGES)
    broken[1]["resources"] = []
    fails(6, "found 0", argv, None, broken)
    fails(6, "no longer lists: concussion", ["datasets"], None, PACKAGES[:5])


def stale_and_blocked() -> None:
    _, payload = ask(["claims", "--topic", "sport"], today=date(2028, 1, 1))
    assert payload["meta"]["warnings"][0].startswith("STALE")
    fails(4, "blocked", ["claims"], None, SkillError(4, "network error: blocked"))


def bad_input() -> None:
    fails(2, "matches more than one: Rugby League; Rugby Union", ["sport", "rugby"])
    fails(2, "unknown sport", ["sport", "quidditch"])
    fails(2, "does not publish", ["claims", "--topic", "sport", "--by", "industry"])
    fails(2, "no year", ["claims", "--topic", "sport", "--year", "2001/02"])
    fails(2, "need --by", ["claims", "--topic", "sport", "--row", "netball"])
    fails(2, "covers one period", ["claims", "--topic", "sport", "--by", "gender", "--across", "region", "--year", "2025/26"])
    _, payload = ask(["claims", "--topic", "sport", "--by", "gender", "--across", "region", "--limit", "5"])
    assert payload["meta"]["truncated"] and len(payload["results"]) == 5


CHECKS = (counts_and_costs, suppressed_and_blank_cells, each_year_uses_the_table_that_is_whole, region_cost_table_is_refused, changed_files_fail, stale_and_blocked, bad_input)
