#!/usr/bin/env python3
"""Contract and parser checks without network access. The workbooks are rebuilt from trimmed real cells."""
import copy
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from test_xlsx import workbook
from contract_test import audit_skill

STATS = "https://www.msd.govt.nz/documents/about-msd-and-our-work/publications-resources/statistics/"
QUARTERLY = STATS + "benefit/2026/quarterly-benefit-fact-sheets-grants-and-cancels-tables-september-2026.xlsx"
MONTHLY = STATS + "monthly-reporting/2026/data-file-monthly-benefits-update-november-2026.xlsx"
CELLS = json.loads(fixture("workbooks.json"))
SHEET = "9. Grants & cancels"


def ask(*args, change=None, today=date(2026, 12, 30), **kw):
    cells = copy.deepcopy(CELLS)
    if change:
        change(cells)
    replies = {cli.files.QUARTERLY: fixture("benefit-index.html"), cli.files.MONTHLY: fixture("monthly-index.html"),
               QUARTERLY: workbook(cells["quarterly"]), MONTHLY: workbook(cells["monthly"])}
    return invoke(*args, replies=replies, today=today, **kw)


def edit(book, sheet, label, column, value, nth=0):
    def change(cells):
        [r for r in cells[book][sheet] if label in r][nth][column] = value
    return change


def check_quarters() -> None:
    rows = ask("quarterly")
    assert rows["results"][-1] == {"benefit": "All main benefits", "quarter": "September 2026", "quarter_end": "2026-09-30", "grants": 55740, "cancels": 50241}
    assert len(rows["results"]) == 5 and rows["meta"]["source_url"] == QUARTERLY and "warnings" not in rows["meta"] and "not of people" in rows["meta"]["notice"]
    trend = ask("quarterly", "--benefit", "jobseeker", "--flow", "grants", "--trend")["results"]
    assert len(trend) == 5 and trend[-1]["grants"] == 43833 and "cancels" not in trend[0]
    work = ask("reasons", "--reason", "work", "--quarter", "2024-03")["results"]
    assert work == [{"reason": "Obtained work", "benefit": "All main benefits", "quarter": "March 2024", "quarter_end": "2024-03-31", "cancels": 20847}]
    assert ask("reasons")["results"][-1]["cancels"] == 50241
    one = ask("reasons", "--benefit", "Jobseeker", "--reason", "obtained")["results"][0]
    assert one["cancels"] == 17394 and one["published_percent"] == 43.3
    ask("reasons", "--benefit", "Jobseeker", "--quarter", "Jun-26", expected=7)
    ask("reasons", "--benefit", "Jobseeker", "--trend", expected=7)


def check_places_and_people() -> None:
    place = ask("regions", "--region", "wellington", "--trend")
    assert "Kāpiti" in place["meta"]["warnings"][0] and len(place["results"]) == 5
    assert "warnings" not in ask("regions", "--region", "wellington")["meta"]
    assert "warnings" not in ask("regions", "--region", "bop", "--trend")["meta"]
    assert ask("regions", "--region", "bop")["results"][0]["grants"] == 5352 and len(ask("regions")["results"]) == 13
    gender = ask("people", "--by", "gender", "--flow", "grants")["results"]
    assert [(r["gender"], r["events"], r["published_percent"]) for r in gender] == [("Male", 30237, 54.2), ("Female", 25134, 45.1), ("Gender Diverse", 372, 0.7)]
    ethnicity = ask("people", "--by", "ethnicity", "--flow", "cancels", "--benefit", "supported")
    assert "total response" in ethnicity["meta"]["warnings"][0] and ethnicity["results"][1]["events"] == 1017
    assert len(ask("people", "--by", "age")["results"]) % 2 == 0


def check_months() -> None:
    month = ask("monthly")
    assert month["results"] == [{"benefit": "All main benefits", "month": "November 2026", "month_end": "2026-11-30", "grants": 21408, "cancels": 16782,
                                 "cancels_by_reason": {"Obtained work": 7539, "Transferred to another benefit": 2208, "Other": 7041}}]
    assert month["meta"]["source_url"] == MONTHLY
    assert ask("monthly", "--benefit", "jobseeker")["results"][0]["grants"] == 13818  # the total, not one of its two parts
    assert ask("monthly", "--benefit", "health")["results"][0]["cancels_by_reason"]["Obtained work"] == 801
    assert [r["month"] for r in ask("monthly", "--benefit", "sole", "--trend")["results"]] == ["November 2025", "October 2026", "November 2026"]


def check_odd_cells() -> None:
    hidden = ask("monthly", change=edit("monthly", SHEET, "Grants", -1, "S"))
    assert hidden["results"][0]["grants"] is None and hidden["results"][0]["grants_withheld"] == "suppressed" and hidden["results"][0]["cancels"] == 16782
    bad = ask("quarterly", change=edit("quarterly", "Timeseries - Grants", "Sole Parent Support", -1, "tbc"))
    assert len(bad["results"]) == 5 and bad["meta"]["partial"] and bad["meta"]["skipped"] == 1 and bad["results"][1]["grants_withheld"] == "unreadable"
    people = ask("people", "--by", "gender", "--flow", "grants", change=edit("quarterly", "Summary - Grants by benefit", "Male", -2, "S"))
    assert people["results"][0]["events"] is None and people["results"][0]["events_withheld"] == "suppressed" and people["results"][1]["events"] == 25134

    def rename(cells):
        for row in cells["monthly"][SHEET]:
            if len(row) > 1 and row[1] == "Cancels":
                row[1] = "Exits"
    ask("monthly", change=rename, expected=6)
    assert "MSD may have changed" in ask("monthly", today=date(2027, 9, 1))["meta"]["warnings"][0]


def check_input() -> None:
    for args in (("quarterly", "--benefit", "student"), ("quarterly", "--quarter", "Sep-20"), ("quarterly", "--quarter", "soon"), ("reasons", "--reason", "lottery"),
                 ("regions", "--region", "Hamilton"), ("monthly", "--month", "Jan-20"), ("monthly", "--month", "Nov-26", "--trend"), ("monthly", "--benefit", ""),
                 ("people",), ("people", "--by", "suburb"), ("quarterly", "--flow", "net"), ()):
        ask(*args, expected=2)
    check_failures(cli.files.QUARTERLY, "quarterly")
    check_failures(cli.files.MONTHLY, "monthly")


def check_regression() -> None:
    assert ask("reasons", "--benefit", "All main benefits", "--trend")["results"] == ask("reasons", "--trend")["results"]
    hidden = ask("monthly", change=edit("monthly", SHEET, "Obtained work", -1, "S"))["results"][0]
    assert hidden["cancels_by_reason_withheld"] == {"Obtained work": "suppressed"}
    ask("monthly", "--month", "2026-11-31", expected=2)
    def older(cells):
        for row in cells["monthly"][SHEET]:
            if "Nov 26" in row:
                row[row.index("Nov 26")] = ""
    ask("monthly", change=older, expected=6)


def check_all() -> None:
    check_regression()
    for check in (check_quarters, check_places_and_people, check_months, check_odd_cells, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
