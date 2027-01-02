#!/usr/bin/env python3
"""Offline checks of StudyLink's application dates and holiday notices against trimmed pages."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
import notices
import studylink
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
NOW = datetime(2026, 12, 22, 9, 0, tzinfo=studylink.nztime.NZ)
CHRISTMAS = "christmas-and-new-year-pay-dates-and-office-hours-for-2026.html"
LABOUR = "2026-labour-weekend-payments-and-office-closures.html"
SUMMER = "summer-season-queries.html"


def call(*argv, code=0, changes=None, failures=None, now=NOW, text=False, moved=None):
    """Run the CLI on the fixtures. `changes` edits a page, `failures` raises for one, `moved` gives a page a new address."""
    def fetch_bytes(url, **options):
        assert options["allowed_hosts"] == {studylink.HOST} and url.startswith(studylink.BASE + "/")
        name = url.rsplit("/", 1)[1]
        if name == "index.html" and "/a-z-products/" in url:
            name = url.split("/")[-2] + ".html"
        failure = (failures or {}).get(name, (failures or {}).get("*"))
        if failure:
            raise failure
        if not (FIXTURES / name).is_file():
            missing = studylink.nzfetch.UnexpectedReply(f"HTTP 404 from {url}")
            missing.status = 404
            raise missing
        page = (FIXTURES / name).read_text(encoding="utf-8")
        for old, new in (changes or {}).get(name, []):
            assert old in page, (name, old)
            page = page.replace(old, new)
        return page.encode(), "text/html", (moved or {}).get(name, url)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(studylink.nzfetch, "fetch_bytes", side_effect=fetch_bytes), \
            patch.object(studylink.nztime, "now", return_value=now), redirect_stdout(out), redirect_stderr(err):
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


def moves(notice):
    return [(r["normal_pay_day"]["date"], r["paid_on"]["date"]) for r in notice["payment_dates"] if r["changed"]]


def check_christmas():
    data = call("holidays", "christmas")
    notice, = data["results"]
    assert not data["meta"]["partial"] and notice["published"] == "2026-12-04" and not notice["not_read"]
    assert moves(notice) == [("2026-12-29", "2026-12-25"), ("2027-01-05", "2027-01-01")]
    same = [r for r in notice["payment_dates"] if not r["changed"]]
    assert len(same) == 4 and {r["paid_on"]["printed"] for r in same} == {"No change"}
    assert same[-1]["normal_pay_day"] == {"printed": "Thursday 7 January", "date": "2027-01-07"}
    assert notice["payment_dates"][0]["week"] == "Week 28 December - 1 January"
    assert [(d["applies_to"], d["declare_before"], d["passed"]) for d in notice["declare_income"]] == [
        ("29 December", "2026-12-24T12:00:00+13:00", False), ("5 January", "2026-12-24T12:00:00+13:00", False)]
    assert [c["date"] for c in notice["closed"]] == ["2026-12-25", "2026-12-26", "2026-12-28", "2027-01-01",
                                                     "2027-01-02", "2027-01-04"]
    assert notice["last_date"] == "2027-01-07" and not notice["notes"]
    late = call("holidays", "christmas", now=datetime(2026, 12, 24, 12, 0, tzinfo=studylink.nztime.NZ))["results"][0]
    assert all(d["passed"] for d in late["declare_income"])

    old = call("holidays", "christmas", "--year", "2025")["results"][0]
    assert moves(old) == [("2025-12-25", "2025-12-24"), ("2026-01-01", "2025-12-31")]
    assert old["declare_income"][1]["applies_to"] == "29 December-4 January"
    assert old["declare_income"][1]["declare_before"] == "2025-12-24T22:00:00+13:00"
    assert "Every date in this notice has passed" in old["notes"][0]
    printed = call("holidays", "christmas", text=True)
    assert "Wednesday 30 December (2026-12-30): No change" in printed and "before 12pm on Thursday 24 December" in printed


def check_other_holidays():
    current = call("holidays")
    assert [n["holidays"] for n in current["results"]] == [["christmas"], ["labour"]]
    labour = current["results"][1]
    assert moves(labour) == [("2026-10-27", "2026-10-24")] and labour["declare_income"] == []
    assert any("does not say when to declare" in note for note in labour["notes"]) and not labour["not_read"]

    king = call("holidays", "kings-birthday")["results"][0]  # not on the current page, so from the archive
    assert moves(king) == [("2026-06-02", "2026-05-30")]
    assert king["declare_income"][0]["applies_to"] == "official pay day is a Tuesday"
    assert king["declare_income"][0]["declare_before"] == "2026-05-28T22:00:00+12:00"
    waitangi = call("holidays", "waitangi")["results"][0]
    assert waitangi["payment_dates"] == [] and "no changes" in waitangi["payment_notes"][0] and not waitangi["not_read"]
    assert moves(call("holidays", "waitangi", "--year", "2025")["results"][0]) == [("2025-02-06", "2025-02-05")]
    easter, anzac = (call("holidays", name, "--year", "2025")["results"][0] for name in ("easter", "anzac"))
    assert easter["source_url"] == anzac["source_url"] and moves(easter) == [("2025-04-22", "2025-04-18")]
    assert easter["closed"][0] == {"printed": "18 April", "date": "2025-04-18", "wording": "Good Friday - 18 April"}
    call("holidays", "diwali", code=2)
    call("holidays", "easter", "--year", "2024", code=2)

    # No holiday notice on the page, or none for this holiday in that year: an empty answer that says so.
    quiet = {"index.html": [("Christmas and New Year pay dates and office hours", "Staying safe online"),
                            ("2026 Labour weekend payments and office closures", "Scholarships")]}
    empty = call("holidays", changes=quiet)
    assert empty["results"] == [] and not empty["meta"]["partial"] and "no holiday notice" in empty["meta"]["warnings"][0]
    # The 2025 notice cannot stand in for the missing 2026 archive.
    call("holidays", "waitangi", changes={"index.html": [("index-2026", "missing")]}, code=6)
    call("holidays", "anzac", changes={"index.html": [("index-20", "other-20")]}, code=6)
    call("holidays", "anzac", "--year", "2026", changes={"index-2026.html": [("8 April 2026", "unknown")]}, code=6)
    gone = call("holidays", "anzac", "--year", "2026", changes={"index-2026.html": [("Anzac Day", "Poppy")]})
    assert gone["results"] == [] and "2026 archive" in gone["meta"]["warnings"][0]


def check_odd_notices():
    """One bad piece is named and the rest of the notice still comes back."""
    data = call("holidays", "christmas", changes={CHRISTMAS: [("Tuesday 29 December", "Monday 29 December")]})
    notice = data["results"][0]
    assert data["meta"]["partial"] and "Monday 29 December" in notice["not_read"][0]
    assert notice["payment_dates"][0]["normal_pay_day"]["date"] is None and len(notice["payment_dates"]) == 6
    data = call("holidays", "christmas", changes={CHRISTMAS: [("declare your income before 12pm on", "tell us around")]})
    assert data["meta"]["partial"] and "declaring income gives no date" in " ".join(data["results"][0]["not_read"])
    data = call("holidays", "christmas", changes={CHRISTMAS: [("If you normally get paid on:", "Pay day")]})
    assert data["meta"]["partial"] and len(data["results"][0]["closed"]) == 6
    data = call("holidays", "labour", changes={LABOUR: [("If you&#39;re normally paid on", "Payments for")]})
    unread = " ".join(data["results"][0]["not_read"])
    assert data["results"][0]["payment_dates"] == [] and "no payment dates" in unread and "Payments for Tuesday" in unread

    blocked = studylink.nzfetch.RateLimited("HTTP 429", retry_after="60")
    data = call("holidays", failures={LABOUR: blocked})
    assert data["meta"]["partial"] and len(data["results"]) == 1
    assert data["meta"]["unavailable"][0]["retry_after"] == "60"
    call("holidays", "labour", code=4, failures={LABOUR: blocked})
    call("holidays", code=5, failures={"*": studylink.nzfetch.FetchError("timed out")})
    call("holidays", "christmas", code=6, changes={CHRISTMAS: [("</main>", "")]})

    dates = notices.Dates(date(2026, 12, 4))
    assert dates.read("5 January") == "2027-01-05" and dates.read("Tuesday 5 January 2027") == "2027-01-05"
    assert dates.read("Monday 5 January 2027") is None and dates.read("31 February") is None and len(dates.problems) == 2
    assert notices.dates_in("for 21-28 December, or 29 December \u2013 4 January, before Friday 1 January") == ["Friday 1 January"]
    assert [notices.clock(t) for t in ("12pm", "midday", "10 pm", "11:59pm", "12am", "midnight")] == [
        "12:00", "12:00", "22:00", "23:59", "00:00", "24:00"]


def check_closures():
    """Only days that the notice says are closed are listed as closed."""
    last = "Monday 4 January, New Year&#39;s Day (observed)"
    for extra in ("We reopen on Tuesday 5 January", "We're open 9am to 1pm on Tuesday 29 December",
                  "Closed from Monday 28 December to Thursday 31 December", "28 December \u2013 4 January, summer break"):
        data = call("holidays", "christmas", changes={CHRISTMAS: [(last, f"{last}</li><li>{extra}")]})
        notice, = data["results"]
        assert [c["date"] for c in notice["closed"]] == ["2026-12-25", "2026-12-26", "2026-12-28", "2027-01-01",
                                                         "2027-01-02", "2027-01-04"], (extra, notice["closed"])
        assert data["meta"]["partial"] and any(extra.replace("\u2013", "-") in line.replace("\u2013", "-")
                                               for line in notice["not_read"]), extra
    lead = "Our offices and contact centres are closed on:"
    data = call("holidays", "christmas", changes={CHRISTMAS: [(lead, "Our contact centres are open on:")]})
    assert data["results"][0]["closed"] == [] and data["meta"]["partial"]


def check_unmoved_pay_days():
    row = call("holidays", "christmas", changes={CHRISTMAS: [("No change", "No changes")]})["results"][0]["payment_dates"][1]
    assert row["changed"] is False and row["paid_on"]["date"] == "2026-12-30"
    row = call("holidays", "christmas", changes={CHRISTMAS: [("No change", "Wednesday 30 December")]})["results"][0]["payment_dates"][1]
    assert row["changed"] is False
    odd = {CHRISTMAS: [("No change", "As usual")]}
    data = call("holidays", "christmas", changes=odd)
    assert data["meta"]["partial"] and data["results"][0]["payment_dates"][1]["changed"] is None
    assert "Wednesday 30 December (2026-12-30): paid As usual" in call("holidays", "christmas", changes=odd, text=True)


def check_refused_apply_notice():
    """A notice that could not be read is not the same as no notice with a date."""
    blocked = studylink.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert call("apply-date", code=4, failures={SUMMER: blocked})["error"]["retry_after"] == "60"
    # An older notice that can be read is given, and the one that could not be read is named.
    front = [("Christmas and New Year pay dates and office hours for 2026", "When to apply")]
    dated = [("for 5 January, declare your income before 12pm on", "Apply by 16 December or")]
    data = call("apply-date", failures={SUMMER: blocked}, changes={"index.html": front, CHRISTMAS: dated})
    assert data["results"][0]["published"] == "2026-12-04" and data["meta"]["partial"]
    assert "Summer season queries" in data["meta"]["warnings"][0]


def check_moved_notice():
    """A notice that now leads to the news list is gone, not a notice."""
    news = studylink.BASE + notices.NEWS
    call("read", "2026/summer-season-queries", code=6, moved={SUMMER: news + "index.html"})
    data = call("read", "2026/summer-season-queries", moved={SUMMER: news + "2027/summer-season-queries.html"})
    assert data["meta"]["source_url"].endswith("/2027/summer-season-queries.html")


def check_apply():
    data = call("apply-date")
    entry, = data["results"]
    assert entry["apply_by"] == {"printed": "16 December", "date": "2026-12-16"} and entry["is_deadline"] is False
    assert entry["every_year"] and any("not a deadline or a cut-off date" in line for line in entry["wording"])
    rules = {r["product"]: " ".join(r["wording"]) for r in data["meta"]["when_to_apply"]}
    assert set(rules) == {"Student Loan", "Student Allowance"} and "any time before or during your course" in rules["Student Loan"]
    assert not data["meta"]["partial"] and not data["meta"]["warnings"]
    assert "StudyLink says this is not a deadline" in call("apply-date", text=True)

    # Found through the archive once it leaves the current page, and marked when it is for an earlier intake.
    aged = call("apply-date", changes={"index.html": [("Summer season queries", "Winter news")]},
                now=datetime(2027, 11, 1, tzinfo=studylink.nztime.NZ))
    assert aged["results"][0]["apply_by"]["date"] == "2026-12-16" and "earlier intake" in aged["meta"]["warnings"][0]
    lost = call("apply-date", changes={SUMMER: [("16 December", "soon")]})
    assert lost["results"] == [] and lost["meta"]["partial"] and len(lost["meta"]["when_to_apply"]) == 2
    firm = call("apply-date", changes={SUMMER: [("16 December is not a deadline or a cut-off date.", "")]})
    assert firm["results"][0]["is_deadline"] is None


def check_lists():
    data = call("notices")
    assert [i["title"] for i in data["results"]][0] == "Summer season queries" and len(data["results"]) == 3
    assert data["meta"]["archive_years"] == [2026, 2025]
    assert len(call("notices", "--year", "2025")["results"]) == 10
    odd = call("notices", changes={"index.html": [("4 December 2026", "soon")]})
    assert len(odd["results"]) == 2 and odd["meta"]["partial"] and "1 entries" in odd["meta"]["warnings"][0]
    call("notices", code=6, changes={"index.html": [('class="listing', 'class="item')]})
    call("notices", "--year", "2019", code=2)

    usual = call("usual")
    assert len(usual["results"]) == 2 and all("by the Sunday" in " ".join(r["wording"]) for r in usual["results"])
    for name in ("2026/summer-season-queries", studylink.BASE + notices.NEWS + "2026/summer-season-queries.html"):
        assert call("read", name)["meta"]["title"] == "Summer season queries"
    call("read", "2026/no-such-notice", code=2)
    call("read", "https://example.com/2026/summer-season-queries.html", code=2)
    call("read", "../../about-studylink/contact-us/index", code=2)


def check_fixtures():
    check_christmas()
    check_other_holidays()
    check_odd_notices()
    check_closures()
    check_unmoved_pay_days()
    check_apply()
    check_refused_apply_notice()
    check_moved_notice()
    check_lists()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)
