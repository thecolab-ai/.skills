#!/usr/bin/env python3
"""Contract and parser checks without network access."""
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

URLS = {key: value[2] for key, value in cli.SERIES.items()}
MONTHLY, HOUSING, QUARTERLY = URLS["benefits-monthly"], URLS["housing-monthly"], URLS["benefits-quarterly"]
PAGES = {MONTHLY: fixture("monthly.html").decode(), HOUSING: fixture("housing.html").decode(), QUARTERLY: fixture("quarterly.html").decode()}


def ask(*args, changes=None, today=date(2026, 12, 30), **kw):
    return invoke(*args, replies={**PAGES, **(changes or {})}, today=today, **kw)


def check_schedule() -> None:
    december = ask("schedule", "--period", "December 2026")
    assert [(r["series"], r["scheduled_date"], r["weekday"]) for r in december["results"]] == [
        ("Benefit Fact Sheets", "2027-01-21", "Thursday"), ("Monthly Benefits Update", "2027-01-22", "Friday"),
        ("Monthly Housing Update", "2027-01-22", "Friday")]
    assert "warnings" not in december and december["meta"]["latest_data"] == "2026-12-10"
    assert len(ask("schedule")["results"]) == 10
    april = ask("schedule", "--published-in", "2027-04")
    assert [r["reporting_period"] for r in april["results"]] == ["March 2027"]  # figures for March come out in April
    assert april["meta"]["timetable_ends"]["Monthly Housing Update"] == "February 2027"
    one = ask("schedule", "--series", "housing-monthly", "--period", "2026-11")
    assert one["results"] == [] and one["asked"] == [HOUSING] and "out now November 2026" in one["meta"]["note"]
    rows = ask("latest")["results"]
    assert [(r["out_now"], r["next_reporting_period"]) for r in rows] == [
        ("November 2026", "December 2026"), ("November 2026", "December 2026"), ("September 2026", "December 2026")]
    # The December release is due on 22 January and is still not out on the 25th: say so, not just "next is January".
    due = ask("latest", "--series", "benefits-monthly", today=date(2027, 1, 25))
    assert due["results"][0]["overdue_reporting_period"] == "December 2026" and "scheduled for 2027-01-22" in due["warnings"][0]
    assert due["results"][0]["next_reporting_period"] == "January 2027"
    out = PAGES[MONTHLY].replace("Update - November 2026", "Update - December 2026")  # out, and still in the timetable
    fresh = ask("latest", "--series", "benefits-monthly", changes={MONTHLY: out}, today=date(2027, 1, 22))
    assert fresh["results"][0]["out_now"] == "December 2026" and fresh["results"][0]["next_reporting_period"] == "January 2027"
    assert "warnings" not in fresh
    late = ask("latest", "--series", "benefits-monthly", today=date(2027, 6, 1))["results"][0]
    assert late["next_scheduled_date"] is None and late["out_now"] == "November 2026"


def check_odd_pages() -> None:
    down = ask("schedule", changes={HOUSING: base.nzfetch.FetchError("timed out")})
    assert len(down["results"]) == 7 and down["meta"]["partial"] and "Monthly Housing Update is missing" in down["warnings"][0]
    odd = ask("schedule", changes={MONTHLY: PAGES[MONTHLY].replace("12 February 2027", "to be confirmed")})
    assert len(odd["results"]) == 9 and odd["meta"]["skipped"] == 1 and "to be confirmed" in odd["warnings"][0]
    wrong = ask("schedule", changes={HOUSING: PAGES[HOUSING].replace("Friday, 12 March", "Monday, 12 March")})
    assert len(wrong["results"]) == 10 and "is a Friday" in wrong["warnings"][0]
    page = PAGES[MONTHLY]
    bare = page[:page.index("<tr> <td>December 2026")] + page[page.index("</table>"):]
    empty = ask("schedule", "--series", "benefits-monthly", changes={MONTHLY: bare})  # headings but no dates yet
    assert empty["results"] == [] and "timetable lists nothing" in empty["meta"]["note"]
    for old, new in (("Release timetable", "Timetable"), ("Published", "Due")):
        ask("schedule", "--series", "benefits-monthly", changes={MONTHLY: page.replace(old, new)}, expected=6)


def check_input() -> None:
    for args in (("schedule", "--period", "Christmas"), ("schedule", "--period", "2026-13"), ("schedule", "--published-in", "January"),
                 ("schedule", "--series", "nz-super"), ("latest", "--period", "2026-12"), ()):
        ask(*args, expected=2)
    check_failures(HOUSING, "schedule", "--series", "housing-monthly")


def check_all() -> None:
    for check in (check_schedule, check_odd_pages, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
