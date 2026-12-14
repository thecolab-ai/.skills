#!/usr/bin/env python3
"""Deterministic repository and parser contract test for nz-select-committees."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
import select_committees as sc  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    # 1. Existing fixture coverage wired into deterministic contract test.
    rows = sc.parse_listing(
        (SKILL_DIR / "tests/fixtures/open.html").read_text(encoding="utf-8"),
        "https://www3.parliament.nz/en/pb/sc/make-a-submission/open/",
        "2026-07-19T00:00:00Z",
    )
    require(len(rows) == 2 and rows[0]["closing_at"].startswith("2026-07-19T23:59:00+"), f"bad open fixture: {rows}")
    detail = sc.parse_detail(
        (SKILL_DIR / "tests/fixtures/detail.html").read_text(encoding="utf-8"),
        rows[0]["source_url"],
        "2026-07-19T00:00:00Z",
    )
    require(detail["membership"][0]["role"] == "Chairperson", f"bad detail fixture: {detail}")

    # 2. Radware/WAF challenge HTML must exit 4 (blocked), not 6 (source_schema_failure).
    radware_html = "<html><head><title>Radware Bot Manager Captcha</title></head><body>radware</body></html>"
    stderr_buf = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", return_value=radware_html):
        with mock.patch.object(sys, "argv", ["cli.py", "open-submissions", "--limit", "2", "--json"]):
            with redirect_stderr(stderr_buf):
                rc = cli.main()
    err = json.loads(stderr_buf.getvalue())
    require(rc == 4 and err.get("error") == "blocked", f"Radware misclassified as rc={rc}, err={err}")

    # 3. Nav links containing 'Members' must NOT leak into membership; Deputy Chairperson must keep its role & clean name.
    nav_and_deputy_html = (
        "<html><body>"
        "<nav><ul><li>Members of Parliament</li><li>Bills</li><li>Hansard</li></ul></nav>"
        "<h1>Health Committee</h1>"
        "<h2>Committee membership</h2>"
        "<ul>"
        "<li>Aroha Example — Chairperson</li>"
        "<li>Jane Doe — Deputy Chairperson</li>"
        "<li>Tane Example — Member</li>"
        "</ul>"
        "</body></html>"
    )
    parsed = sc.parse_detail(
        nav_and_deputy_html,
        "https://www3.parliament.nz/en/pb/sc/scl/health/",
        "2026-12-14T00:00:00Z",
    )
    roles = [(m["name"], m["role"]) for m in parsed["membership"]]
    require(
        roles == [
            ("Aroha Example", "Chairperson"),
            ("Jane Doe", "Deputy Chairperson"),
            ("Tane Example", "Member"),
        ],
        f"membership leaked nav or misclassified Deputy Chairperson: {roles}",
    )

    # 4. Membership headings with inline markup must still be matched without leaking nav.
    for heading_html in (
        '<h2><span>Members</span></h2>',
        '<h2><a id="members">Committee <em>membership</em></a></h2>',
        '<h3><span class="title">Membership</span></h3>',
    ):
        inline_heading_html = (
            "<html><body>"
            "<nav><ul><li>Members of Parliament</li></ul></nav>"
            "<h1>Environment Committee</h1>"
            f"{heading_html}"
            "<ul>"
            "<li>Aroha Example — Chairperson</li>"
            "<li>Tane Example — Member</li>"
            "</ul>"
            "<h2>Evidence</h2>"
            "<ul><li>Not a member</li></ul>"
            "</body></html>"
        )
        parsed_inline = sc.parse_detail(
            inline_heading_html,
            "https://www3.parliament.nz/en/pb/sc/scl/environment/",
            "2026-12-14T00:00:00Z",
        )
        inline_roles = [(m["name"], m["role"]) for m in parsed_inline["membership"]]
        require(
            inline_roles == [("Aroha Example", "Chairperson"), ("Tane Example", "Member")],
            f"inline-markup membership heading {heading_html!r} dropped members: {inline_roles}",
        )

    # 5. A preceding "Membership eligibility" heading must not hide the real Committee membership roster.
    eligibility_then_roster_html = (
        "<html><body>"
        "<h1>Finance and Expenditure Committee</h1>"
        "<h2>Membership eligibility</h2>"
        "<ul><li>Must be a sitting Member of Parliament</li></ul>"
        "<h2>Committee membership</h2>"
        "<ul>"
        "<li>Aroha Example — Chairperson</li>"
        "<li>Tane Example — Member</li>"
        "</ul>"
        "<h2>Evidence</h2>"
        "<ul><li>Not a member</li></ul>"
        "</body></html>"
    )
    parsed_elig = sc.parse_detail(
        eligibility_then_roster_html,
        "https://www3.parliament.nz/en/pb/sc/scl/finance-and-expenditure/",
        "2026-12-14T00:00:00Z",
    )
    elig_roles = [(m["name"], m["role"]) for m in parsed_elig["membership"]]
    require(
        elig_roles == [("Aroha Example", "Chairperson"), ("Tane Example", "Member")],
        f"Membership eligibility heading captured instead of real roster: {elig_roles}",
    )

    test_membership_heading_and_roster_fixtures()
    test_membership_regression_table()

    # 6. Malformed clock time in deadline must not crash with uncaught ValueError.
    d_val, ts_val, tz_val = sc.parse_deadline("Submissions close 19 July 2026 at 13:75pm.")
    require(d_val == "2026-07-19" and ts_val is None and tz_val is None, f"unexpected bad-time parse: {(d_val, ts_val, tz_val)}")


def test_membership_heading_and_roster_fixtures() -> None:
    roster = "<ul><li>Aroha Example — Chairperson</li></ul>"
    eligibility = "<h2>Membership eligibility</h2><ul><li>Must be a sitting Member of Parliament</li></ul>"
    for name, body, expected in (
        ("inline heading", "<h2><span>Members</span></h2>" + roster, [("Aroha Example", "Chairperson")]),
        ("preceding eligibility list", eligibility + "<h2>Committee membership</h2>" + roster,
         [("Aroha Example", "Chairperson")]),
        ("current select committee members", "<h2>Current Select Committee <em>Members</em>:</h2>" + roster,
         [("Aroha Example", "Chairperson")]),
        ("members of the committee", "<h2>Members of the committee</h2>" + roster,
         [("Aroha Example", "Chairperson")]),
        ("named committee membership", "<h2>Finance and Expenditure Committee membership</h2>" + roster,
         [("Aroha Example", "Chairperson")]),
        ("role-bearing list after a links list",
         "<h2>Members</h2><ul><li>Download biographies</li></ul><section>" + roster + "</section>",
         [("Aroha Example", "Chairperson")]),
        ("named committee members with an ordered roster and criteria section",
         "<h2>Members of the <em>Health Committee</em></h2>"
         "<ol><li><a>Hana Example</a> &ndash; <strong>Deputy Chairperson</strong></li></ol>"
         "<h3>Committee membership criteria</h3><ul><li>Sam Example — Member</li></ul>",
         [("Hana Example", "Deputy Chairperson")]),
        ("names-only roster", "<h2>Committee membership</h2><ul><li>Tane Example</li></ul>",
         [("Tane Example", "Member")]),
    ):
        result = sc.parse_detail(
            "<main><h1>Committee detail</h1>" + body + "</main>",
            "https://www3.parliament.nz/en/pb/sc/scl/finance-and-expenditure/",
            "2026-12-14T00:00:00Z",
        )
        actual = [(row["name"], row["role"]) for row in result["membership"]]
        require(actual == expected, f"{name}: expected {expected}, got {actual}")



def test_membership_regression_table() -> None:
    import unittest
    import test_regressions

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_regressions.MembershipRegressionTable)
    outcome = unittest.TestResult()
    suite.run(outcome)
    failures = [str(test) + ": " + trace.strip().splitlines()[-1] for test, trace in outcome.failures + outcome.errors]
    require(not failures, f"membership regression table failed: {failures}")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
