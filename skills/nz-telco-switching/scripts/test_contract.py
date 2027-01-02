#!/usr/bin/env python3
"""Offline checks against the switching pages of a real report and trimmed index pages."""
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

HTML = json.loads((SKILL / "tests/fixtures/pages_html.json").read_text(encoding="utf-8"))
PAGES = json.loads((SKILL / "tests/fixtures/pages.json").read_text(encoding="utf-8"))
WHEN = "2026-12-30T00:00:00Z"


def rows(raw: list) -> list[dict]:
    return [{"y": y, "size": size, "way": 0, "text": " | ".join(t for t, _ in cells), "cells": [(t, "same colour" if h else None) for t, h in cells]}
            for y, size, cells in raw]


def ask(*argv: str, survey: list | None = None, port: list | None = None, body: bytes = b"%PDF-1.7", html: dict = HTML) -> tuple[int, dict]:
    survey = PAGES["survey"] if survey is None else survey
    port = PAGES["porting"] if port is None else port

    def fake(url, hosts, **_):
        page = {cli.RESEARCH: "research", cli.MONITORING: "annual"}.get(url) or ("release" if "/research/" in url else None)
        if page and isinstance(html[page], Fail):
            raise html[page]
        return Reply(html[page].encode() if page else body, url, WHEN)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), redirect_stdout(out), redirect_stderr(err), \
            patch.object(cli, "read_pdf", return_value=[{"page": p["page"], "rows": rows(p["rows"])} for p in survey]), \
            patch.object(cli, "open_pdf", return_value=(3, lambda n: {"rows": rows(port) if n == 2 else []})):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def tables() -> None:
    code, data = ask("switching")
    rows_ = {(r["customers"], r["service"], r["measure"]): r for r in data["results"]}
    assert code == 0 and len(data["results"]) == len(rows_) == 12 and data["meta"]["partial"] is False
    assert data["meta"]["report"] == "jan-jun-2026" and data["meta"]["latest_data"] == "2026-06-30" and data["meta"]["source_url"].endswith(".pdf")
    assert [v["percent"] for v in rows_["residential", "mobile", "changed"]["values"]] == [7, 6, 6]
    assert [v["percent"] for v in rows_["sme", "mobile", "changed"]["values"]] == [10, 9, 9]
    good = rows_["residential", "broadband", "satisfied_with_process"]
    assert [(v["percent"], v["respondents"]) for v in good["values"]] == [(73, 299), (71, 249), (77, 224)]
    # The label sits on lines above and below its figures, and white side labels are not part of it.
    assert rows_["residential", "mobile", "satisfied_with_information"]["label"] == "Satisfaction with the information provided on the plan / offer before you signed up"
    # The source labels this table as plan changes although it is under provider switching.
    assert "changing your broadband plan" in rows_["sme", "broadband", "satisfied_with_process"]["label"] and any("SME broadband rows" in n for n in data["meta"]["notes"])

    _, data = ask("plans", "--customers", "residential", "--service", "mobile")
    assert len(data["results"]) == 5 and {r["topic"] for r in data["results"]} == {"plans"}
    first = data["results"][3]["values"][0]
    assert first["percent"] is None and first["respondents"] is None  # "n/a" is not asked, never zero


def port() -> None:
    code, data = ask("porting")
    row, = data["results"]
    assert code == 0 and (row["value"], row["unit"], row["period_end"], row["page"]) == (24400, "ports per month", "2025-06-30", 2)
    assert row["quote"].endswith("broadly consistent with the prior year.") and row["report"].startswith("2025 Telecommunications Monitoring Report")
    assert ask("porting", port=[])[0] == 6


def lists() -> None:
    _, data = ask("reports")
    # The page lists the 2026 report last, and one January to March report that is not in this series.
    assert [r["report"] for r in data["results"]] == ["jan-jun-2026", "jul-dec-2025", "jan-jun-2024", "2025", "2024", "2020"]
    assert not any("nfographic" in r["title"] or "Questionnaire" in r["title"] for r in data["results"])
    code, data = ask("reports", html={**HTML, "annual": Fail(5, "network error: timed out")})
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 3


def faults() -> None:
    # One damaged row is counted and the rest are returned.
    broken = copy.deepcopy(PAGES["survey"])
    page = next(p for p in broken if any("Changed mobile provider" in c[0] for r in p["rows"] for c in r[2]))
    row = next(r for r in page["rows"] if any(c[0] == "76%" for c in r[2]))
    next(c for c in row[2] if c[0] == "76%")[0] = "seventy"
    code, data = ask("switching", "--customers", "residential", survey=broken)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 5
    for old, new in (("Jan-Jun 26", "bad heading"), ("7%", "700%"), ("126", "1,2,6")):
        bad = copy.deepcopy(PAGES["survey"])
        cell = next(c for p in bad if p["page"] == (66 if old == "126" else 24)
                    for r in p["rows"] for c in r[2] if c[0] == old)
        cell[0] = new
        code, data = ask("switching", survey=bad)
        assert code == 0 and data["meta"]["partial"]
        mobile = [r for r in data["results"] if r["customers"] == "residential" and r["service"] == "mobile"]
        if old == "126":
            assert mobile[1]["values"][-1]["respondents"] is None
        else:
            assert not mobile
    stale = copy.deepcopy(PAGES["survey"])
    next(c for p in stale if p["page"] == 24 for r in p["rows"] for c in r[2] if c[0] == "Jan-Jun 26")[0] = "Jan-Jun 24"
    assert any("do not reach" in s for s in ask("switching", survey=stale)[1]["meta"]["skipped_reasons"])
    bad_port = copy.deepcopy(PAGES["porting"])
    bad_port[0][2][0][0] = bad_port[0][2][0][0].replace("24,400", "24,4")
    assert ask("porting", port=bad_port)[0] == 6
    lone = [p for p in PAGES["survey"] if p is not PAGES["survey"][1]]
    code, data = ask("switching", survey=lone)
    assert code == 0 and data["meta"]["partial"] and any("no residential mobile table" in r for r in data["meta"]["skipped_reasons"])

    assert ask("switching", survey=[])[0] == 6
    assert ask("switching", "--report", "jan-jun-2024", survey=[])[0] == 7
    assert ask("switching", body=b"<html>")[0] == 6
    assert ask("switching", html={**HTML, "release": "<main></main>"})[0] == 6
    assert ask("switching", html={**HTML, "research": "<main></main>"})[0] == 6
    assert ask("switching", html={**HTML, "research": Fail(4, "network error: blocked", "30")})[1]["error"]["retry_after"] == "30"
    for argv in (("switching", "--report", "2024"), ("switching", "--customers", "business"), ("plans", "--service", "tv")):
        code, data = ask(*argv)
        assert code == 2 and data["results"] == [], argv
    # An older report asked for by name says its own period.
    code, data = ask("switching", "--report", "jul-dec-2025")
    assert data["meta"]["partial"] and "not at the report's own period" in data["meta"]["skipped_reasons"][0]


def fixtures() -> None:
    tables()
    port()
    lists()
    faults()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
