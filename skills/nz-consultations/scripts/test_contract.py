#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for nz-consultations."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"

sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from govt_consultations import parse_consultations, parse_date_range  # noqa: E402
from result_contract import validate_result_envelope  # noqa: E402


def _fixture_and_parser_checks() -> int:
    assertions = 0

    def check(condition: bool, message: str) -> None:
        nonlocal assertions
        if not condition:
            raise AssertionError(message)
        assertions += 1

    # 1. Existing base fixture still parses cleanly.
    base_html = (FIXTURES / "consultations.html").read_text(encoding="utf-8")
    base_rows = parse_consultations(base_html, cli.SOURCE_URL, "2026-07-19T00:00:00Z")
    check(len(base_rows) == 2, f"expected 2 base rows, got {len(base_rows)}")
    check(
        base_rows[0]["opens_on"] == "2026-06-15" and base_rows[0]["closes_on"] == "2026-07-28",
        f"unexpected base dates: {base_rows[0]}",
    )
    check(
        base_rows[0]["detail_url"] != base_rows[0]["submission_url"]
        and str(base_rows[0]["submission_url"]).endswith("/submit"),
        "detail_url and submission_url must stay distinct",
    )

    # 2. Edge-case fixture: void tags (<meta>, <link>, <br>, <br/>, <wbr>, <img>, <img/>, <hr>, <input>),
    # nested <div> inside cards, and cross-year / full-month / en-dash date ranges.
    edge_html = (FIXTURES / "consultations_edge_cases.html").read_text(encoding="utf-8")
    edge_rows = parse_consultations(edge_html, cli.SOURCE_URL, "2026-01-10T00:00:00Z")
    check(len(edge_rows) == 4, f"void tags must not drop subsequent cards: expected 4 rows, got {len(edge_rows)}")
    check(
        [row["title"] for row in edge_rows]
        == [
            "Summer fisheries settings review",
            "Cross-year freshwater standards",
            "Building code insulation review",
            "Short regional transport survey",
        ],
        f"unexpected edge titles: {[row['title'] for row in edge_rows]}",
    )
    check(
        edge_rows[0]["summary"] == "Line one Line two Extra note",
        f"unexpected summary across void tags: {edge_rows[0]['summary']!r}",
    )
    check(
        edge_rows[0]["opens_on"] == "2025-12-15" and edge_rows[0]["closes_on"] == "2026-01-31",
        f"cross-year explicit date range failed: {edge_rows[0]}",
    )
    check(
        edge_rows[1]["opens_on"] == "2025-12-15" and edge_rows[1]["closes_on"] == "2026-01-31",
        f"cross-year implicit date range failed: {edge_rows[1]}",
    )
    check(
        edge_rows[2]["opens_on"] == "2026-05-01"
        and edge_rows[2]["closes_on"] == "2026-06-30"
        and edge_rows[2]["status"] == "closed",
        f"full month date range failed: {edge_rows[2]}",
    )
    check(
        edge_rows[3]["opens_on"] == "2026-05-10"
        and edge_rows[3]["closes_on"] == "2026-05-24"
        and str(edge_rows[3]["submission_url"]).endswith("/survey"),
        f"en-dash compact date range failed: {edge_rows[3]}",
    )

    # 2b. Single <br> in an outer wrapper must not swallow the following card into the first card.
    single_void_html = (
        '<!doctype html><html><body><div class="listing">'
        '<div class="cl-item"><h3 class="cli-title">Card One</h3>'
        '<div class="cli-meta"><span class="cli-agencies">Agency One</span>'
        '<span class="cli-date">15 Jun to 28 Jul 2026</span><span class="cli-status">Open</span></div>'
        '<div class="cli-description"><p>Part A<br>Part B</p></div>'
        '<div class="cli-link"><a href="https://www.govt.nz/consultations/one">One</a></div></div>'
        '<div class="cl-item"><h3 class="cli-title">Card Two</h3>'
        '<div class="cli-meta"><span class="cli-agencies">Agency Two</span>'
        '<span class="cli-date">15 Dec 2025 to 31 Jan 2026</span><span class="cli-status">Open</span></div>'
        '<div class="cli-description"><p>Second card<br/></p></div>'
        '<div class="cli-link"><a href="https://www.govt.nz/consultations/two">Two</a></div></div>'
        "</div></body></html>"
    )
    single_void_rows = parse_consultations(single_void_html, cli.SOURCE_URL, "2026-01-10T00:00:00Z")
    check(
        len(single_void_rows) == 2 and [row["title"] for row in single_void_rows] == ["Card One", "Card Two"],
        f"single void tag merged/dropped subsequent card: {single_void_rows}",
    )

    # 3. Direct parse_date_range checks across cross-year, same-year, full-month, dash, single-date, and invalid inputs.
    date_cases = [
        ("15 Dec 2025 to 31 Jan 2026", ("2025-12-15", "2026-01-31")),
        ("15 Dec to 31 Jan 2026", ("2025-12-15", "2026-01-31")),
        ("15 Jun 2026 to 28 Jul 2026", ("2026-06-15", "2026-07-28")),
        ("15 Jun to 28 Jul 2026", ("2026-06-15", "2026-07-28")),
        ("1 May to 30 June 2026", ("2026-05-01", "2026-06-30")),
        ("15 December 2025 to 31 January 2026", ("2025-12-15", "2026-01-31")),
        ("1 Sept to 30 Oct 2026", ("2026-09-01", "2026-10-30")),
        ("10\u201324 May 2026", ("2026-05-10", "2026-05-24")),
        ("10-24 May 2026", ("2026-05-10", "2026-05-24")),
        ("10\u201424 May 2026", ("2026-05-10", "2026-05-24")),
        ("10 to 24 May 2026", ("2026-05-10", "2026-05-24")),
        ("15 Jun \u2013 28 Jul 2026", ("2026-06-15", "2026-07-28")),
        ("15 Dec 2025 \u2013 31 Jan 2026", ("2025-12-15", "2026-01-31")),
        ("29 Feb to 15 Jan 2025", ("2024-02-29", "2025-01-15")),
        ("29 Feb to 15 Mar 2025", (None, None)),
        ("28 Jul 2026", (None, "2026-07-28")),
        ("Closes 28 Jul 2026", (None, "2026-07-28")),
        ("Opens 15 Jun 2026", ("2026-06-15", None)),
        ("31 Jan 2026 to 15 Dec 2025", (None, None)),
        ("25\u201310 May 2026", (None, None)),
        ("Ongoing", (None, None)),
        ("", (None, None)),
    ]
    for raw, (expected_open, expected_close) in date_cases:
        parsed = parse_date_range(raw)
        check(
            parsed == {"opens_on": expected_open, "closes_on": expected_close},
            f"parse_date_range({raw!r}) returned {parsed!r}, expected ({expected_open!r}, {expected_close!r})",
        )

    # 4. Parser fails closed when no consultation cards exist.
    try:
        parse_consultations("<html><body><div class='empty'>Nothing</div></body></html>", cli.SOURCE_URL, "2026-07-19T00:00:00Z")
    except ValueError:
        check(True, "empty listing must raise ValueError")
    else:
        raise AssertionError("empty listing did not fail closed")

    return assertions


def _cli_validation_and_contract_checks() -> int:
    assertions = 0

    def check(condition: bool, message: str) -> None:
        nonlocal assertions
        if not condition:
            raise AssertionError(message)
        assertions += 1

    # 1. Invalid --limit and --days MUST fail with exit code 2 BEFORE any network fetch.
    invalid_cases = [
        ["open", "--limit", "0", "--json"],
        ["open", "--limit", "-5", "--json"],
        ["open", "--limit", "101", "--json"],
        ["recently-closed", "--limit", "0", "--json"],
        ["closing-soon", "--days", "-1", "--json"],
        ["closing-soon", "--days", "367", "--json"],
        ["closing-soon", "--days", "7", "--limit", "0", "--json"],
        ["agency", "Maritime", "--limit", "0", "--json"],
        ["topic", "fisheries", "--limit", "101", "--json"],
        ["consultation", "coastal-navigation", "--limit", "0", "--json"],
    ]
    for argv in invalid_cases:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", ["cli.py", *argv]),
            patch.object(
                cli.nzfetch,
                "fetch_text",
                side_effect=AssertionError(f"fetch_text must not be called for invalid args {argv}"),
            ),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            rc = cli.main()
        check(rc == 2, f"expected exit 2 for {argv}, got {rc} (stderr={stderr.getvalue()!r})")
        err_payload = json.loads(stderr.getvalue())
        check(
            err_payload.get("error") == "invalid_input_or_source_schema",
            f"unexpected error payload for {argv}: {err_payload}",
        )

    # 2. Subprocess check (no network needed): invalid --limit / --days exit 2 cleanly.
    cli_path = Path(__file__).with_name("cli.py")
    for argv in (["open", "--limit", "0", "--json"], ["closing-soon", "--days", "-1", "--json"]):
        completed = subprocess.run(
            [sys.executable, str(cli_path), *argv],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        check(completed.returncode == 2, f"subprocess {argv} exited {completed.returncode}: {completed.stderr}")
        check("Traceback" not in completed.stderr, f"subprocess {argv} emitted traceback")

    # 3. Valid boundary inputs (--limit 1, --limit 100, --days 0, --days 366) succeed with mocked HTML.
    edge_html = (FIXTURES / "consultations_edge_cases.html").read_text(encoding="utf-8")
    for argv, expected_max in (
        (["open", "--limit", "1", "--json"], 1),
        (["open", "--limit", "100", "--json"], 3),
        (["closing-soon", "--days", "0", "--json"], 3),
        (["closing-soon", "--days", "366", "--json"], 3),
        (["recently-closed", "--limit", "10", "--json"], 1),
    ):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", ["cli.py", *argv]),
            patch.object(cli.nzfetch, "fetch_text", return_value=edge_html),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            rc = cli.main()
        check(rc == 0 and stderr.getvalue() == "", f"valid args {argv} failed: rc={rc}, stderr={stderr.getvalue()!r}")
        payload = json.loads(stdout.getvalue())
        envelope_errors = validate_result_envelope(payload)
        check(not envelope_errors, f"envelope errors for {argv}: {envelope_errors}")
        check(len(payload["data"]) <= expected_max, f"too many rows for {argv}: {len(payload['data'])}")

    # 4. Schema, blocked, rate-limited, and transport errors map to stable exit codes.
    error_cases = [
        ("<html><body>No items</body></html>", None, 6),
        (None, cli.nzfetch.Blocked("blocked by upstream"), 4),
        (None, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
        (None, cli.nzfetch.FetchError("network timeout"), 5),
    ]
    for html_body, exc, expected_rc in error_cases:
        stderr = io.StringIO()
        patch_kwargs = {"side_effect": exc} if exc is not None else {"return_value": html_body}
        with (
            patch.object(sys, "argv", ["cli.py", "open", "--json"]),
            patch.object(cli.nzfetch, "fetch_text", **patch_kwargs),
            contextlib.redirect_stderr(stderr),
        ):
            rc = cli.main()
        check(rc == expected_rc, f"expected exit {expected_rc}, got {rc} (stderr={stderr.getvalue()!r})")

    return assertions


def main() -> int:
    result = audit_skill(SKILL_DIR)
    if result["ok"]:
        try:
            result["fixture_assertions"] += _fixture_and_parser_checks()
            result["fixture_assertions"] += _cli_validation_and_contract_checks()
            result["checks"].extend(
                ["void_tag_html_parser", "date_range_parser", "pre_fetch_arg_validation", "error_exit_codes"]
            )
        except Exception as exc:
            result["ok"] = False
            result["errors"].append(f"{type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
