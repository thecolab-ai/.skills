#!/usr/bin/env python3
"""Offline behaviour tests for nz-visa-times, using trimmed copies of the real pages."""
from __future__ import annotations

import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
from unittest import mock

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
MONTHLY = (FIXTURES / "monthly.html").read_text(encoding="utf-8")
WAITS = (FIXTURES / "visitor-waits.html").read_text(encoding="utf-8")


def run_cli(page: object, *argv: str, now: datetime = datetime(2026, 12, 22)) -> tuple[int, dict]:
    def fetch(url: str) -> str:
        if isinstance(page, Exception):
            raise page
        return str(page)

    out = io.StringIO()
    with mock.patch.object(cli, "fetch_page", fetch), mock.patch.object(cli, "nz_now", lambda: now), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def swap(old: str, new: str, page: str = MONTHLY) -> str:
    assert old in page, old
    return page.replace(old, new, 1)


def test_times_and_meaning() -> None:
    code, body = run_cli(MONTHLY, "times", "visitor", "visa")
    assert code == 0 and [r["visa"] for r in body["results"]] == ["Visitor Visa"]
    record = body["results"][0]
    assert {p: record["last_4_weeks"][p] for p in cli.POINTS} == {"p50": 5, "p80": 12, "p90": 15}
    assert record["latest_month"] == {"month": "2026-11", "p50": 7, "p80": 12, "p90": 15}
    assert record["date_published"] is None and "does not state" in record["date_note"]
    assert "decided" in record["figures"]["p80"] and "working days" in record["figures"]["unit"]
    assert body["meta"]["latest_data"] == "2026-11" and record["warnings"] == []


def test_partial_name_returns_every_match() -> None:
    assert {r["visa"] for r in run_cli(MONTHLY, "times", "visitor")[1]["results"]} == {"Visitor Visa", "Partner of a New Zealander Visitor Visa"}
    assert [r["visa"] for r in run_cli(MONTHLY, "times", "spouse", "visa")[1]["results"]] == ["Partner of a New Zealander Visitor Visa"]
    assert [r["group"] for r in run_cli(MONTHLY, "times", "student")[1]["results"]] == ["Student visa"]


def test_unknown_visa_is_an_error_that_lists_types() -> None:
    for query in ("golden visa", "visa", "???", "skilled migrant"):
        for command in ("times", "trend"):
            code, body = run_cli(MONTHLY, command, *query.split())
            assert code == 2 and body["results"] == [] and "Visitor Visa" in body["error"]["message"], query
    assert "waits command" in run_cli(MONTHLY, "times", "nzeta")[1]["error"]["message"]
    assert run_cli(WAITS, "waits", "mars")[0] == 2
    assert run_cli(WAITS, "waits", "visitor", "--match", "golden")[0] == 2


def test_trend_uses_the_months_on_the_page() -> None:
    record = run_cli(MONTHLY, "trend", "visitor visa")[1]["results"][0]
    assert [m["month"] for m in record["months"]] == ["2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06"]
    assert record["change_in_working_days"] == {"from": "2026-06", "to": "2026-11", "p50": 3, "p80": 4, "p90": 3}


def test_old_or_future_page() -> None:
    record = run_cli(MONTHLY, "times", "visitor visa", now=datetime(2027, 3, 1))[1]["results"][0]
    assert "out of date" in record["warnings"][0]
    assert run_cli(MONTHLY, "times", "visitor visa", now=datetime(2026, 10, 1))[0] == 6


def test_changed_page_fails_closed() -> None:
    broken = {
        "empty": "<html><body>Maintenance</body></html>",
        "unit": MONTHLY.replace("work days", "days"),
        "column": swap("80% of applications", "75% of applications"),
        "blank": swap("<td>12</td>", "<td></td>"),
        "suppressed": swap("<td>12</td>", "<td>n/a</td>"),
        "order": swap("<td>12</td>", "<td>99</td>"),
        "period": swap("in the last 4 weeks</caption>", "in the last 8 weeks</caption>"),
        "month": swap("October — 2026", "Octember — 2026"),
        "repeat": swap("October — 2026", "November — 2026"),
    }
    for name, page in broken.items():
        code, body = run_cli(page, "times", "visitor visa")
        assert code == 6 and body["error"]["type"] == "schema_failure" and body["results"] == [], name


def test_waits() -> None:
    code, body = run_cli(WAITS, "waits", "visitor")
    assert code == 0 and len(body["results"]) == 4
    visitor, nzeta = body["results"][0], body["results"][-1]
    assert visitor["average_wait_time"] == "1 week" and visitor["most_completed_within"] == "2.5 weeks"
    assert "most_completed_within" not in nzeta and nzeta["allow_for"] == "3 days" and "does not define" in nzeta["meaning"]
    assert body["meta"]["source_url"].endswith("visitor-visa-and-nzeta-wait-times/")
    for page in (WAITS.replace("updated weekly", "updated"), swap("Most completed within</th>", "Longest</th>", WAITS), swap("2.5 weeks", "TBC", WAITS), "<p>x</p>"):
        assert run_cli(page, "waits", "visitor")[0] == 6


def test_blocked_site() -> None:
    code, body = run_cli(cli.SourceError(4, "blocked", retry_after="30"), "list")
    assert code == 4 and body["error"]["retry_after"] == "30" and body["results"] == []


def run() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    return len(tests)


if __name__ == "__main__":
    print(f"[PASS] {run()} offline tests")
