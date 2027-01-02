#!/usr/bin/env python3
"""Contract and parser checks without network access. Workbooks are rebuilt from trimmed real cells, the dashboard from its real text."""
import copy
import json
from datetime import date
from unittest.mock import patch

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from test_xlsx import workbook
from contract_test import audit_skill

HOME = "https://www.msd.govt.nz/documents/about-msd-and-our-work/publications-resources/statistics/studylink/"
ALLOWANCE = HOME + "2026/sep/student-allowance-datafile-january-to-september-2026.xlsx"
LOAN = HOME + "2026/sep/student-loan-datafile-january-to-september-2026.xlsx"
DASHBOARD = {"2026-09": HOME + "2026/sep/student-data-dashboard-a3-jan-sep-2026.pdf", "2025-12": HOME + "2025/dec/student-data-dashboard-a3-jan-dec-2025.pdf"}
CELLS, TEXT = json.loads(fixture("workbooks.json")), json.loads(fixture("dashboard-text.json"))


def ask(*args, change=None, lines=None, today=date(2026, 12, 30), extra=None, **kw):
    cells = copy.deepcopy(CELLS)
    if change:
        change(cells)
    replies = {cli.INDEX: fixture("index.html"), cli.ARCHIVE: fixture("archive.html"), ALLOWANCE: workbook(cells["allowance"]), LOAN: workbook(cells["loan"]),
               **{url: key.encode() for key, url in DASHBOARD.items()}, **(extra or {})}

    def read_pdf(body):
        return [{"rows": [{"text": t} for t in (lines or TEXT[body.decode()])]}]
    with patch.object(cli.pdf_text, "read_pdf", read_pdf):
        return invoke(*args, replies=replies, today=today, **kw)


def check_overview() -> None:
    now = ask("overview")
    assert [r["students"] for r in now["results"]] == [164151, 154938, 54894, 45681, 109257, 9213]
    assert now["results"][3]["group"] == "Both schemes" and now["meta"]["latest_data"] == "January to September 2026"
    assert now["meta"]["change_on_same_months_a_year_before"] == "12,426 more students in either scheme (8.2 percent)"
    # Rounded on its own, the 2025 overlap is 43,200, not the 43,203 the other figures add to.
    assert [r["students"] for r in ask("overview", "--release", "Dec-25")["results"]] == [154929, 145605, 52527, 43200, 102402, 9327]
    ask("overview", lines=["Student support update | January to September 2026", "164,151 students received student support. 54,894 students"], expected=6)
    ask("overview", lines=[t.replace("September", "June") for t in TEXT["2026-09"]], expected=6)


def check_totals() -> None:
    loan = ask("loan")
    assert loan["meta"]["source_url"] == LOAN and len(loan["results"]) == 12 and "warnings" not in loan["meta"]
    assert loan["results"][6] == {"component": "Fees", "year": 2026, "covers": "January to September 2026", "students": 144111, "amount_nzd": 1245547356, "average_nzd": 8643}
    assert loan["results"][3]["amount_nzd"] == -81545250 and "average_nzd" not in loan["results"][3]
    assert loan["results"][-1] == {"component": "Total", "year": 2026, "covers": "January to September 2026", "students": 154938}
    allowance = ask("allowance", "--year", "2026")["results"]
    assert [(r["component"], r["students"]) for r in allowance] == [("Student Allowance", 54891), ("Accommodation", 34260), ("Total", 54894)]
    assert allowance[2]["amount_nzd"] == 536163240
    assert [r["year"] for r in ask("allowance", "--trend")["results"]][::3] == [2001, 2024, 2025, 2026]
    assert [cli.component(t) for t in ("Total number", "Total amount paid", "Total repayment and refunds", "Repayments and refunds", "Average Accommodation")] == [
        "total", "total", "repayment and refunds", "repayment and refunds", "accommodation"]


def check_breakdowns() -> None:
    types = ask("breakdown", "--scheme", "allowance", "--by", "provider", "--year", "2026")
    names = [r["provider"] for r in types["results"]]
    assert "University" in names and "COE" not in names and types["meta"]["zero_rows_left_out"] > 10 and "not named institutions" in types["meta"]["warnings"][0]
    assert not any(name[-1].isdigit() for name in names) and cli.label("COE/NZIST/Polytechnic1") == "COE/NZIST/Polytechnic"
    fees = ask("breakdown", "--scheme", "loan", "--by", "provider-dollars")["results"]
    assert next(r for r in fees if r["provider"] == "University" and r["year"] == 2025)["amount_nzd"] == 778955776
    gender = ask("breakdown", "--scheme", "allowance", "--by", "gender", "--year", "2026")["results"]
    assert [(r["gender"], r["students"]) for r in gender] == [("Gender diverse", 855), ("Female", 31761), ("Male", 22275), ("Total", 54894)]
    ages = ask("breakdown", "--scheme", "allowance", "--by", "age", "--year", "2026")["results"]
    assert ages[0]["age"] == "17 or less" and ages[0]["students"] == 123 and ages[-1]["students"] == 54894
    maori = ask("breakdown", "--scheme", "allowance", "--by", "ethnicity", "--year", "2026")
    assert maori["results"][1] == {"ethnicity": "Māori", "year": 2026, "covers": "January to September 2026", "students": 11376, "published_percent": 21}
    assert "total response" in maori["meta"]["warnings"][0]
    ask("breakdown", "--scheme", "loan", "--by", "circumstances", expected=7)


def check_odd() -> None:
    def cell(label, value):
        def change(cells):
            [r for r in cells["loan"]["1. Numbers and amounts"] if len(r) > 1 and r[1].strip() == label][0][-1] = value
        return change
    hidden = ask("loan", change=cell("Living costs", "S"))["results"][8]
    assert hidden["students"] is None and hidden["students_withheld"] == "suppressed" and hidden["amount_nzd"] == 606425636
    bad = ask("loan", change=cell("Fees", "see note"))
    assert bad["meta"]["partial"] and bad["meta"]["skipped"] == 1 and len(bad["results"]) == 12 and any("Fees, 2026" in w for w in bad["meta"]["warnings"])

    def months(cells):
        for row in cells["loan"]["1. Numbers and amounts"]:
            row[:] = [c.replace("September", "June") for c in row]
    ask("loan", change=months, expected=6)  # the sheet must cover the months the link names

    def gone(cells):
        cells["loan"]["1. Totals"] = cells["loan"].pop("1. Numbers and amounts")
    ask("loan", change=gone, expected=6)
    assert "MSD may have changed" in ask("loan", today=date(2027, 9, 1))["meta"]["warnings"][0]


def check_input() -> None:
    for args in (("loan", "--year", "1980"), ("loan", "--release", "May-26"), ("loan", "--release", "soon"), ("loan", "--trend", "--year", "2026"),
                 ("breakdown", "--scheme", "loan"), ("breakdown", "--scheme", "bursary", "--by", "age"), ("breakdown", "--scheme", "loan", "--by", "campus"), ()):
        ask(*args, expected=2)
    found = ask("releases")
    assert [r["release"] for r in found["results"]] == ["September 2026", "June 2026", "December 2025"] and all(r["loan"] and r["dashboard"] for r in found["results"])
    check_failures(cli.INDEX, "loan")
    ask("loan", extra={LOAN: base.nzfetch.Blocked("HTTP 403")}, expected=4)
    ask("loan", extra={LOAN: b"<html>sorry</html>"}, expected=6)


def check_regression() -> None:
    for url in (cli.INDEX, cli.ARCHIVE):
        ask("releases", extra={url: b"<html><body>Unavailable</body></html>"}, expected=6)
    no_loan = {url: fixture(name).replace(b".xlsx", b".missing")
               for url, name in ((cli.INDEX, "index.html"), (cli.ARCHIVE, "archive.html"))}
    ask("loan", "--release", "Dec-25", extra=no_loan, expected=6)
    ask("loan", "--release", "2026-09-31", expected=2)
    ask("loan", "--trend", "--year", "0", expected=2)


def check_all() -> None:
    check_regression()
    for check in (check_overview, check_totals, check_breakdowns, check_odd, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
