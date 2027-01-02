#!/usr/bin/env python3
"""Offline checks of the student hardship rates against trimmed StudyLink pages."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
import studylink
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
RATES = "jobseeker-support-student-hardship-rates.html"
TABLES = "jobseeker-support-student-hardship-income-deduction-table.html"
TODAY = date(2026, 12, 30)


def call(*argv, code=0, changes=(), failure=None, today=TODAY, text=False):
    """Run the CLI on the fixtures. `changes` are (old, new) edits to the page it asks for."""
    def fetch_bytes(url, **options):
        assert options["allowed_hosts"] == {studylink.HOST} and options["same_page"]
        if failure:
            raise failure
        page = (FIXTURES / url.rsplit("/", 1)[1]).read_text(encoding="utf-8")
        for old, new in changes:
            assert old in page, old
            page = page.replace(old, new)
        return page.encode(), "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(studylink.nzfetch, "fetch_bytes", side_effect=fetch_bytes), \
            patch.object(studylink, "today", return_value=today), redirect_stdout(out), redirect_stderr(err):
        got = cli.main([*argv] if text else [*argv, "--json"])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if text:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert "status" not in data and data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert ("error" in data) == bool(code)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_rates():
    data = call("rates")
    got = [(r["situation"], r["detail"], r["after_tax"], r["before_tax"]) for r in data["results"]]
    assert got == [
        ("Single, 16- 17", None, 324.5, 367.88),
        ("Single, 18-19", "live with parents", 276.46, 309.65),
        ("Single, 18-19", "don't live with parents", 324.5, 367.88),
        ("Single, 20-24", None, 324.5, 367.88),
        ("Single, 25 or over", None, 372.55, 426.12),
        ("Single with children", None, 521.52, 606.69),
        ("Partner, no children", "Total", 633.94, 717.5),
        ("Partner, no children", "Each", 316.97, 358.75),
        ("Partner, with children", "Total", 669.4, 760.48),
        ("Partner, with children", "Each", 334.7, 380.24),
        ("Been in hospital for more than 13 weeks", None, 58.34, None),
    ], got
    meta = data["meta"]
    assert not meta["partial"] and not meta["warnings"] and meta["latest_data"] == "2026-11-01"
    assert [r["paid_to"] for r in data["results"][6:8]] == ["both partners together", "each partner"]
    assert {r["per"] for r in data["results"]} == {"week"}

    assert len(call("rates", "--situation", "single 16-17")["results"]) == 1
    assert len(call("rates", "--situation", "Partner")["results"]) == 4
    error = call("rates", "--situation", "single 40", code=2)["error"]["message"]
    assert "Single, 25 or over" in error
    call("rates", "--situation", "!!", code=2)
    printed = call("rates", text=True)
    assert "$316.97 after tax, $358.75 before tax, paid to each partner" in printed
    assert "$58.34 after tax, not published before tax" in printed


def check_odd_rates():
    # One bad row, column order upside, and a heading that lost its table: the rest still comes back.
    data = call("rates", changes=[("$276.46", "call us")])
    assert data["meta"]["partial"] and len(data["results"]) == 10 and "live with parents" in data["meta"]["skipped"][0]
    assert "NOT READ" in call("rates", text=True, changes=[("$276.46", "call us")])
    assert call("rates", "--situation", "partner", changes=[("$276.46", "call us")])["meta"]["partial"] is False
    upside = call("rates", "--situation", "20-24", code=6, changes=[("$324.50", "$424.50")])
    assert "Single, 20-24" in upside["error"]["message"]  # after tax can't be more than before tax
    data = call("rates", changes=[("<td>Each</td>", "<td>Both</td>")])
    assert data["meta"]["partial"] and len(data["results"]) == 10
    data = call("rates", changes=[("your benefit rate will reduce to $58.34", "your benefit rate will reduce")])
    assert "no rate under this heading" in data["meta"]["skipped"][0]

    assert "before the 1 April 2027" in call("rates", today=date(2027, 4, 1))["meta"]["warnings"][0]
    assert not call("rates", today=date(2027, 3, 31))["meta"]["warnings"]
    call("rates", code=6, changes=[("After tax", "Net")])
    call("rates", code=6, changes=[("</main>", "")])
    limited = studylink.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert call("rates", code=4, failure=limited)["error"]["retry_after"] == "60"
    call("rates", code=5, failure=studylink.nzfetch.FetchError("timed out"))


def check_deductions():
    data = call("deductions")
    assert [(t["household"], t["total_rows"]) for t in data["results"]] == [
        ("Single, no children", 28), ("Single with children", 41), ("Couples", 49)]
    single, parent, couple = data["results"]
    assert single["rows"][0] == {"gross_income": 170, "deducted": 7} and single["rows"][-1]["deducted"] == 373.1
    assert parent["rows"][-1] == {"gross_income": 957, "deducted": 521.9}
    assert couple["rows"][-1] == {"gross_income": 1117, "deducted": 334.95}
    assert couple["deducted_from"] == "each partner's benefit" and "70 cents" in single["rule"][1]
    assert "just an estimate" in data["meta"]["warnings"][0] and "2025-03-28" in data["meta"]["warnings"][1]
    assert not data["meta"]["partial"]

    def rows(income):
        table = call("deductions", "--household", "single", "--income", income)["results"][0]
        return table["match"], [r["gross_income"] for r in table["rows"]]
    assert rows("190") == ("exact", [190]) and rows("200") == ("between rows", [190, 210])
    assert rows("100") == ("below the first row", [170]) and rows("2000") == ("above the last row", [693])
    for wrong in ("-5", "nan", "lots"):
        call("deductions", "--income=" + wrong, code=2)
    call("deductions", "--household", "family", code=2)

    data = call("deductions", changes=[("$ 1,117", "over")])
    assert data["meta"]["partial"] and data["results"][2]["total_rows"] == 48
    data = call("deductions", changes=[("<span>Couples</span>", "<span>Partners</span>")])
    assert data["meta"]["partial"] and "Couples" in data["meta"]["skipped"][0]
    call("deductions", "--household", "couple", code=6, changes=[("<span>Couples</span>", "<span>Partners</span>")])
    call("deductions", code=6, changes=[("Gross Income", "Income")])


def check_rules():
    text = "\n".join(line for s in call("rules", "hardship")["results"] for line in s["text"])
    assert "$4,300" in text and "stand-down" in text and "  - 18 or older if you do not have dependant children" in text
    found = call("rules", "break", "--find", "16 weeks")["results"]
    assert [s["section"] for s in found] == ["Break of more than 3 weeks"]
    family = [("</h1>", "</h1><p>Support for whānau</p>")]
    assert call("rules", "break", "--find", "whanau", changes=family)["results"]
    markup = (FIXTURES / "break-between-study.html").read_text(encoding="utf-8")
    hollow = [(markup.split("</h1>")[1].split("</main>")[0], "")]
    call("rules", "break", "--find", "study", code=6, changes=hollow)
    none = call("rules", "emergency-benefit", "--find", "parking")
    assert none["results"] == [] and "parking" in none["meta"]["warnings"][0]
    call("rules", "winz", code=2)
    call("rules", "break", "--find", " ", code=2)


def check_fixtures():
    check_rates()
    check_odd_rates()
    check_deductions()
    check_rules()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)
