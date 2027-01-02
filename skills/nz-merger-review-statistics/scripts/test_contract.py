#!/usr/bin/env python3
"""Offline checks against the real text and positions of both published tables."""
from __future__ import annotations

import copy
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from frame import Fail, Reply  # noqa: E402

TABLES = json.loads((SKILL / "tests/fixtures/tables.json").read_text(encoding="utf-8"))
PAGE = (SKILL / "tests/fixtures/page.html").read_text(encoding="utf-8")
WHEN = "2026-12-30T00:00:00Z"


def ask(*argv: str, page_count: int = 1, unreadable: str | None = None, tables: dict = TABLES, page: str | Fail = PAGE, body: bytes = b"%PDF-1.7") -> tuple[int, dict]:
    def fake(url, hosts, **_):
        if isinstance(page, Fail):
            raise page
        return Reply(page.encode() if url == cli.PAGE else body, url, WHEN)

    rows = [{"way": way, "y": y, "size": size, "hidden": None, "text": " | ".join(cells), "cells": [(c, None) for c in cells], "at": at}
            for way, y, size, cells, at in tables[argv[0]]]
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), patch.object(cli, "read_pdf", return_value=[{"rows": rows, "unreadable": unreadable}] * page_count), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def pick(data: dict, section: str, measure: str) -> dict:
    row, = [r for r in data["results"] if r["act_section"] == section and r["measure"] == measure]
    return row


def mergers() -> None:
    code, data = ask("mergers")
    assert code == 0 and len(data["results"]) == 16 and data["meta"]["partial"] is False and data["meta"]["latest_data"] == "2025-12-31"
    assert data["meta"]["source_url"].endswith("Mergers-determinations-and-enforcement-statistics.pdf")
    # The full year and the half year stay apart.
    decided = pick(data, "section 66", "Total applications decided")
    assert [(v["financial_year"], v["period"], v["value"]) for v in decided["values"]] == [
        ("2024/25", "full year to 30 June", 6), ("2025/26", "half year to 31 December", 3)]
    assert [v["value"] for v in pick(data, "section 66", "Average working days to decision")["values"]] == [115, 90]
    assert [v["value"] for v in pick(data, "section 66", "Average working days to decision where no SOI/LOI issued")["values"]] == [65, 33]
    # An average of 0 with nothing decided is explained.
    assert "nothing was decided" in pick(data, "section 67", "Average working days to decision")["values"][1]["remark"]

    _, data = ask("mergers", "--year", "all", "--section", "clearances")
    for row in data["results"]:
        assert len(row["values"]) == 26
        if row["unit"] == "number":
            assert sum(v["value"] or 0 for v in row["values"]) == row["total_all_years"], row["measure"]
    # The process started in 2006/07: earlier years are not zero.
    late = pick(data, "section 66", "SOUI/LOUI issued")["values"]
    assert late[5]["value"] is None and late[5]["published"].startswith("Not applicable") and (late[6]["financial_year"], late[6]["value"]) == ("2006/07", 1)
    # A footnote mark beside a figure is not part of it.
    _, data = ask("mergers", "--year", "21/22")
    assert pick(data, "section 66", "SOI/LOI issued")["values"][0]["value"] == 10 and any(n.startswith("⁴ In 2021/2022") for n in data["meta"]["notes"])


def trade_practices() -> None:
    code, data = ask("trade-practices", "--year", "2016/17")
    assert code == 0 and len(data["results"]) == 18 and data["meta"]["partial"] is False
    first = pick(data, "section 65A", "Total applications decided")["values"][0]
    assert first["value"] is None and first["published"] == "Not applicable – regime did not exist"
    assert pick(data, "section 58", "No jurisdiction (no lessening of competition)")["values"][0]["value"] == 0
    _, data = ask("trade-practices", "--section", "collaborative", "--year", "2021/22")
    assert pick(data, "section 65A", "Average working days to decision")["values"][0]["value"] == 158 and len(data["results"]) == 8


def faults() -> None:
    broken = copy.deepcopy(TABLES)
    row = next(r for r in broken["mergers"] if r[3][0] == "Unconditional clearance")
    del row[3][5], row[4][5]  # one figure lost: the row no longer lines up, so it is left out and named
    code, data = ask("mergers", tables=broken)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 15 and "Unconditional clearance" in data["meta"]["skipped_reasons"][0]
    broken = copy.deepcopy(TABLES)
    next(r for r in broken["mergers"] if r[3][0] == "Declined")[3][1] = "6"
    code, data = ask("mergers", tables=broken)
    assert data["meta"]["partial"] and "do not add to the published total" in data["meta"]["skipped_reasons"][0]
    broken = copy.deepcopy(TABLES)
    next(r for r in broken["mergers"] if r[3][0] == "Financial year")[3][0] = "Year"
    assert ask("mergers", tables=broken)[0] == 6
    assert ask("mergers", page_count=2)[0] == 6
    assert ask("mergers", unreadable="missing text")[1]["meta"]["partial"]
    assert ask("mergers", page=Fail(4, "blocked"))[0] == 4
    assert not any("Counts are applications" in note for note in ask("mergers", "--section", "investigations")[1]["meta"]["notes"])
    broken = copy.deepcopy(TABLES)
    head = next(r for r in broken["mergers"] if r[3][0] == "Financial year")
    assert ask("mergers", tables={"mergers": [head, [1, head[1]-10, 5, ["Label"], [52]]]})[0] == 6
    head[3][1:] = [" ".join(head[3][1:])]
    assert ask("mergers", tables=broken)[0] == 6
    broken = copy.deepcopy(TABLES)
    row = next(r for r in broken["mergers"] if r[3][0] == "SOI/LOI issued ¹")
    del row[3][1], row[4][1]  # lost zero, so the total still matches
    _, data = ask("mergers", "--year", "all", tables=broken)
    assert data["meta"]["partial"]
    assert pick(data, "section 66", "SOI/LOI issued")["values"][0]["published"] == "blank"
    broken["mergers"] = [r for r in TABLES["mergers"] if not r[3][0].startswith("Authorisations")]
    assert ask("mergers", tables=broken)[0] == 6
    assert ask("mergers", body=b"<html>")[0] == 6 and ask("mergers", page="<main></main>")[0] == 6
    assert ask("mergers", page=Fail(5, "network error: timed out"))[0] == 5
    for argv in (("mergers", "--year", "2030/31"), ("mergers", "--year", "2025"), ("mergers", "--year", "2024/25 HY"), ("mergers", "--section", "collaborative")):
        code, data = ask(*argv)
        assert code == 2 and data["results"] == [], argv


def fixtures() -> None:
    mergers()
    trade_practices()
    faults()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
