#!/usr/bin/env python3
"""Offline checks on a trimmed copy of Oranga Tamariki's key data tables (file dated August 2025)."""
from __future__ import annotations

import contextlib
import copy
import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import cli
import keytables
from fixture_workbook import build
from support import SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
BOOK = json.loads((FIXTURES / "key-tables.json").read_text(encoding="utf-8"))
FILE = "/assets/Uploads/About-us/Information-releases/stats-about-how-we-work-with-children/Key-data-tables-v2.xlsx"
PAGE = f'<a href="{FILE}">Key data tables</a><a href="/assets/other.xlsx">Other</a>'
IN_CARE, ROC = "Custody of the CE", "Total Reports of Concern"


def ask(argv: list[str], book: Any = None, page: Any = PAGE, today: date = date(2025, 9, 1)) -> tuple[int, dict[str, Any]]:
    """Run the real CLI with the page and workbook replaced by fixtures."""

    def fake_fetch(url: str, host: str, *, max_bytes: int | None = None) -> bytes:
        reply = page if url == keytables.PAGE_URL else (BOOK if book is None else book)
        if isinstance(reply, SkillError):
            raise reply
        if isinstance(reply, dict):
            return build(reply)
        return reply if isinstance(reply, bytes) else reply.encode()

    saved = keytables.fetch, cli.current_date
    keytables.fetch, cli.current_date = fake_fetch, lambda: today
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        keytables.fetch, cli.current_date = saved
    return code, json.loads(out.getvalue())


def fails(code: int, text: str, argv: list[str], book: Any = None, page: Any = PAGE) -> None:
    got, payload = ask(argv, book, page)
    assert got == code and payload["results"] == [], (got, payload)
    assert text in payload["error"]["message"], payload["error"]


def edited(sheet: str, old: object, new: object) -> dict[str, Any]:
    """Replace the first cell equal to old on one sheet."""
    book = copy.deepcopy(BOOK)
    for row in book[sheet]:
        if old in row:
            row[row.index(old)] = new
            return book
    raise AssertionError(f"{old!r} is not on {sheet}")


def published_figures() -> None:
    code, payload = ask(["get", "in-care"])
    assert code == 0 and [(r["period"], r["value"]) for r in payload["results"]][-1] == ("on 30 June 2025", 4023)
    assert payload["meta"]["latest_data"] == "2025-06-30" and "excluding" in payload["meta"]["population"] and "warnings" not in payload["meta"]
    _, payload = ask(["get", "reports-of-concern", "--region", "northland", "--year", "latest"])
    assert payload["results"][0]["value"] == 6761 and payload["results"][0]["region"] == "Te Tai Tokerau"
    assert "each report" in payload["meta"]["unit"]
    _, payload = ask(["get", "in-care", "--region", "northland", "--ethnicity", "māori", "--year", "2024/25"])
    assert [r["value"] for r in payload["results"]] == [194]
    _, payload = ask(["get", "baby-entries-to-care", "--by", "age"])
    assert [r["value"] for r in payload["results"]] == [26, 24, 17, 27, 55, 149]


def hidden_cells_stay_hidden() -> None:
    _, payload = ask(["get", "in-care", "--region", "northland", "--by", "ethnicity", "--year", "2013/14"])
    cells = {r["ethnicity"]: r for r in payload["results"]}
    # Subtracting the shown groups from the total would expose the two hidden ones together. The skill must not.
    assert cells["Total"]["value"] == 292
    for group in ("Māori-Pacific", "Pacific"):
        assert cells[group]["value"] is None and "suppressed" in cells[group]["status"]
    assert cells["Not Specified"]["value"] is None and "does not say" in cells["Not Specified"]["status"]
    assert "23" not in json.dumps(payload["results"])
    _, payload = ask(["get", "baby-entries-to-care", "--by", "region", "--year", "2020/21"])
    hidden = {r["region"] for r in payload["results"] if "suppressed" in r["status"]}
    assert hidden == {"Waikato", "Upper South", "YJ/Other"} and all(r["value"] is None for r in payload["results"] if r["region"] in hidden)
    _, payload = ask(["get", "baby-entries-to-care", "--ethnicity", "not specified", "--year", "2020/21"])
    assert payload["results"][0]["value"] is None and "not a zero" in payload["results"][0]["status"]


def source_faults_are_told() -> None:
    _, payload = ask(["get", "youth-justice-fgc-children", "--by", "ethnicity", "--year", "2013/14"])
    held = {r["ethnicity"]: r for r in payload["results"]}
    assert held["Māori"]["value"] is None and "look swapped" in held["Māori-Pacific"]["status"] and held["Total"]["value"] == 2798
    _, payload = ask(["get", "baby-entries-to-care", "--year", "2023/24"])
    assert "157 by ethnicity" in payload["meta"]["warnings"][0] and "161 by region" in payload["meta"]["warnings"][0]


def changed_files_fail() -> None:
    fails(6, "ethnic groups are", ["get", "in-care"], edited(IN_CARE, "Pacific", "Pasifika"))
    fails(6, "unexpected columns", ["get", "in-care"], edited(IN_CARE, "Region", "District"))
    fails(6, "unexpected value", ["get", "in-care"], edited(IN_CARE, 249, "x"))
    fails(6, "unexpected value", ["get", "in-care"], edited(IN_CARE, 249, 24.5))
    fails(6, "unexpected total row", ["get", "in-care"], edited(IN_CARE, "Total as at 30 June 2025", "Total latest"))
    fails(6, "unexpected columns", ["get", "baby-entries-to-care"], edited("Distinct entries 0-12mth old", "Pre-birth", "Unborn"))
    short = copy.deepcopy(BOOK)
    del short[ROC][-1]
    fails(6, "have no year", ["get", "reports-of-concern"], short)
    fails(6, "no worksheet", ["get", "further-action"])
    fails(6, "not an .xlsx", ["get", "in-care"], b"<html></html>")
    fails(6, "found 0", ["get", "in-care"], None, "<html>moved</html>")
    fails(6, "found 2", ["get", "in-care"], None, PAGE + PAGE.replace("v2", "v3"))
    blocked = SkillError(4, "network error: blocked")
    fails(4, "blocked", ["get", "in-care"], blocked, blocked)
    fails(4, "blocked", ["get", "in-care"], blocked)
    fails(5, "timed out", ["get", "in-care"], None, SkillError(5, "network error: timed out"))
    _, payload = ask(["get", "in-care"], None, blocked)
    assert "may be a newer one" in payload["meta"]["warnings"][0] and payload["results"][-1]["value"] == 4023


def stale_data_is_flagged() -> None:
    _, payload = ask(["get", "in-care"], today=date(2026, 12, 22))
    assert payload["meta"]["warnings"][0].startswith("STALE")
    _, payload = ask(["get", "in-care", "--region", "waikato", "--year", "latest"])
    assert payload["results"][0]["period"] == "on 30 June 2023"
    assert "stop at 2022/23" in payload["meta"]["warnings"][0] and "Waikato and Bay of Plenty" in payload["meta"]["warnings"][0]
    _, payload = ask(["get", "in-care", "--region", "northland"])
    assert any("boundaries" in w for w in payload["meta"]["warnings"])


def one_split_can_lag() -> None:
    """Regression: a split that stopped a year before the others crashed, and a missing one did too."""
    def without(first_column: str, gone: Any) -> dict[str, Any]:
        book, inside = copy.deepcopy(BOOK), False
        rows = []
        for row in book["Distinct entries 0-12mth old"]:
            if row and str(row[0]).lower() == "financial year":
                inside = row[1] == first_column
            if not (inside and row and gone(str(row[0]))):
                rows.append(row)
        return {**book, "Distinct entries 0-12mth old": rows}

    newest = lambda text: text.endswith("2024/25")
    for split, column in (("age", "Pre-birth"), ("ethnicity", "Māori"), ("region", "Te Tai Tokerau")):
        code, payload = ask(["get", "baby-entries-to-care", "--by", split], without(column, newest))
        warnings = payload["meta"]["warnings"]
        assert code == 0 and {r["period"] for r in payload["results"]} == {"year to 30 June 2024"}, payload
        assert payload["meta"]["latest_data"] == "2024-06-30" and warnings[0].startswith(f"STALE: the figures by {split} stop at 2023/24"), warnings
        assert not any("different regions" in warning for warning in warnings), warnings
    _, payload = ask(["get", "baby-entries-to-care", "--region", "northland", "--year", "latest"], without("Te Tai Tokerau", newest))
    assert "stop at 2023/24" in payload["meta"]["warnings"][0] and not any("different regions" in w for w in payload["meta"]["warnings"]), payload["meta"]
    fails(6, "no figures for baby-entries-to-care by age", ["get", "baby-entries-to-care", "--by", "age"], without("Pre-birth", lambda text: True))
    _, payload = ask(["get", "baby-entries-to-care", "--by", "age"])
    assert not any("by age" in w for w in payload["meta"].get("warnings", [])) and payload["meta"]["latest_data"] == "2025-06-30"


def bad_input() -> None:
    fails(2, "unknown region", ["get", "in-care", "--region", "atlantis"])
    fails(2, "invalid choice", ["get", "adoptions"])
    fails(2, "not published by age", ["get", "in-care", "--by", "age"])
    fails(2, "years are", ["get", "in-care", "--year", "2009/10"])
    fails(2, "together", ["get", "baby-entries-to-care", "--region", "waikato", "--ethnicity", "pacific"])
    _, payload = ask(["get", "in-care", "--by", "region", "--year", "all", "--limit", "2"])
    assert payload["meta"]["truncated"] and len(payload["results"]) == 2


CHECKS = (published_figures, hidden_cells_stay_hidden, source_faults_are_told, changed_files_fail, stale_data_is_flagged, one_split_can_lag, bad_input)
