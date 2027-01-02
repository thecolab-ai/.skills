#!/usr/bin/env python3
"""Offline checks of the Student Loan limits against trimmed StudyLink pages."""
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
TODAY = date(2026, 12, 30)


def serve(changes=None, failures=None):
    """Answers requests from the fixtures. `changes` edits a page, `failures` raises for one."""
    def fetch_bytes(url, **options):
        assert options["allowed_hosts"] == {studylink.HOST} and url.startswith(studylink.BASE)
        name = url.rsplit("/", 1)[1]
        failure = (failures or {}).get(name, (failures or {}).get("*"))
        if failure:
            raise failure
        path = FIXTURES / name
        if not path.is_file():
            missing = studylink.nzfetch.UnexpectedReply(f"HTTP 404 from {url}")
            missing.status = 404
            raise missing
        page = path.read_text(encoding="utf-8")
        for old, new in (changes or {}).get(name, []):
            assert old in page, (name, old)
            page = page.replace(old, new)
        return page.encode(), "text/html", url
    return fetch_bytes


def call(*argv, code=0, changes=None, failures=None, today=TODAY, text=False):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(studylink.nzfetch, "fetch_bytes", side_effect=serve(changes, failures)), \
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


def by_name(data):
    return {row["what"]: row for row in data["results"]}


def check_limits():
    data = call("limits")
    rows = by_name(data)
    assert len(rows) == data["meta"]["total"] == len(cli.LIMITS) and not data["meta"]["partial"]
    living = rows["Living costs, maximum"]
    assert (living["amount"], living["unit"], living["per"]) == (333.48, "NZD", "week")
    assert living["effective_from"] == "2026-04-01" and living["page_modified"] == "2026-03-31"
    assert any("less than $333.48" in line for line in living["conditions"])
    course = rows["Course-related costs (books, stationery, computer), maximum"]
    assert course["amount"] == 1000 and course["per"].startswith("Student Loan account")
    assert rows["Compulsory course fees"]["amount"] is None and "No dollar limit" in rows["Compulsory course fees"]["note"]
    assert rows["Compulsory course fees for fixed wing or helicopter pilot training, maximum"]["amount"] == 35000
    assert rows["Establishment fee, added to the loan balance"]["amount"] == 60
    assert rows["Study a loan can cover, usual lifetime limit"]["amount"] == 7
    extras = {name: row["amount"] for name, row in rows.items() if name.startswith("Extension")}
    assert list(extras.values()) == [1, 3, 3, 3]
    long_course = rows["Extension for a long undergraduate qualification, maximum extra"]
    assert "- Bachelor of Veterinary Science at Massey University" in long_course["conditions"]
    assert len(data["meta"]["restrictions"]) == 3 and any("55 or older" in r for r in data["meta"]["restrictions"])
    assert 333.38 not in [row["amount"] for row in data["results"]]  # that is a Student Allowance rate

    fees = call("limits", "--component", "compulsory-fees", "--component", "establishment-fee")
    assert {r["component"] for r in fees["results"]} == {"compulsory-fees", "establishment-fee"}
    printed = call("limits", "--component", "living-costs", text=True)
    assert "$333.48 per week" in printed and "In force from 2026-04-01" in printed


def check_partial():
    blocked = studylink.nzfetch.RateLimited("HTTP 429", retry_after="60")
    data = call("limits", failures={"course-fees.html": blocked})
    assert data["meta"]["partial"] and len(data["results"]) == len(cli.LIMITS) - 3
    assert data["meta"]["unavailable"][0]["retry_after"] == "60" and len(data["meta"]["missing"]) == 3

    data = call("limits", changes={"course-related-costs.html": [("$1000", "about $1000")]})
    assert data["meta"]["partial"] and "Course-related" in data["meta"]["missing"][0]
    assert len(data["results"]) == len(cli.LIMITS) - 1

    # A reworded restriction is still passed on.
    data = call("limits", "--component", "living-costs",
                changes={"index.html": [("If you&#39;re 55 or older", "Students 55 or older")]})
    assert len(data["meta"]["restrictions"]) == 3 and any(r.startswith("Students 55") for r in data["meta"]["restrictions"])

    # The two pages, or the page and the 1 April notice, can disagree after a rate change.
    data = call("limits", "--component", "living-costs", changes={"living-costs.html": [("$333.48", "$340.00")]})
    assert len(data["meta"]["warnings"]) == 2 and data["results"][0]["effective_from"] is None
    data = call("limits", "--component", "living-costs", today=date(2027, 4, 2))
    assert "1 April 2027 notice could not be read" in data["meta"]["warnings"][0] and data["meta"]["partial"]
    assert data["results"][0]["amount"] == 333.48 and data["results"][0]["effective_from"] is None
    # Before 1 April the figure in force is still last year's.
    assert call("limits", "--component", "living-costs", today=date(2027, 3, 31))["results"][0]["effective_from"] == "2026-04-01"

    call("limits", code=4, failures={"*": blocked})
    call("limits", code=5, failures={"*": studylink.nzfetch.FetchError("timed out")})
    call("limits", "--component", "efts", code=6, changes={
        "how-many-loans-you-can-get.html": [("EFTS", "units")], "index.html": [("EFTS", "units")]})
    call("limits", "--component", "course-related-costs", code=6,
         changes={"course-related-costs.html": [("</main>", "")]})


def check_other_commands():
    row = call("adjustment")["results"][0]
    assert (row["amount"], row["effective_from"], row["published"]) == (333.48, "2026-04-01", "2026-03-18")
    row = call("adjustment", "--year", "2025")["results"][0]
    assert (row["amount"], row["effective_from"]) == (323.43, "2025-04-01")
    call("adjustment", "--year", "2024", code=2)
    call("adjustment", "--year", "2027", code=2)
    call("adjustment", "--year", "2027", code=5, today=date(2027, 2, 1))
    call("adjustment", code=6, changes={"changes-to-payments-from-1-april-2026.html": [("living cost component", "costs")]})

    sections = call("rules", "efts")["results"]
    assert sections[0]["section"] is None and any("Doctorate" in (s["section"] or "") for s in sections)
    assert not any("MyStudyLink account" in line for s in sections for line in s["text"])
    found = call("rules", "overview", "--find", "you\u2019re 55 or older")["results"]
    assert [s["section"] for s in found] == ["What you can get"]
    family = [("</h1>", "</h1><p>Support for whānau</p>")]
    assert call("rules", "overview", "--find", "whanau", changes={"index.html": family})["results"]
    markup = (FIXTURES / "index.html").read_text(encoding="utf-8")
    hollow = [(markup.split("</h1>")[1].split("</main>")[0], "")]
    call("rules", "overview", "--find", "study", code=6, changes={"index.html": hollow})
    none = call("rules", "overview", "--find", "parking")
    assert none["results"] == [] and "parking" in none["meta"]["warnings"][0]
    assert "parking" in call("rules", "overview", "--find", "parking", text=True)

    call("limits", "--component", "allowance", code=2)
    call("rules", "allowance", code=2)
    call("rules", "overview", "--find", "", code=2)
    call("nothing", code=2)


def check_refusals():
    """The firewall answers some requests with its own page, as HTTP 400 or as HTTP 200."""
    refused = studylink.nzfetch.UnexpectedReply("HTTP 400")
    refused.status = 400
    with patch.object(studylink.nzfetch, "error_reply", return_value=b"<title>Request Rejected</title>"):
        assert "firewall" in call("rules", "overview", code=4, failures={"*": refused})["error"]["message"]
    call("rules", "overview", code=5, failures={"*": refused})
    call("rules", "overview", code=4, changes={"index.html": [("<title>StudyLink</title>", "<title>Request Rejected</title>")]})
    call("rules", "overview", code=6, failures={"*": studylink.nzfetch.WrongPage("moved")})


def check_fixtures():
    check_limits()
    check_partial()
    check_other_commands()
    check_refusals()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)
