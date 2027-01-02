#!/usr/bin/env python3
"""Contract and parser checks without network access. The workbooks are rebuilt from trimmed real cells."""
import copy
import json
from datetime import date

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from test_xlsx import workbook
from contract_test import audit_skill

INDEX = cli.files.QUARTERLY
STEM = "https://www.msd.govt.nz/documents/about-msd-and-our-work/publications-resources/statistics/benefit/2026/quarterly-benefit-fact-sheets-"
REGIONAL, NATIONAL = STEM + "w-i-supplementary-tables-september-2026.xlsx", STEM + "national-benefit-tables-september-2026.xlsx"
CELLS = json.loads(fixture("workbooks.json"))


def ask(*args, change=None, today=date(2026, 12, 30), extra=None, **kw):
    cells = copy.deepcopy(CELLS)
    if change:
        change(cells)
    replies = {INDEX: fixture("benefit-index.html"), REGIONAL: workbook(cells["regional"]), NATIONAL: workbook(cells["national"]), **(extra or {})}
    return invoke(*args, replies=replies, today=today, **kw)


def edit(sheet, label, column, value, nth=0, book="regional"):
    """Change one cell in the nth row with this label."""
    def change(cells):
        rows = [r for r in cells[book][sheet] if len(r) > 1 and r[1] == label]
        rows[nth][column] = value
    return change


def check_grants() -> None:
    food = ask("grants", "--region", "auckland", "--item", "food")
    assert food["results"] == [{"region": "Auckland", "quarter": "September 2026", "quarter_end": "2026-09-30", "reason": "Food",
                                "grants": 17886, "amount_nzd": 2234230}]
    assert "278,601 grants (Food)" in food["meta"]["warnings"][0]  # most food grants are made by national units
    assert food["meta"]["source_url"] == REGIONAL and food["meta"]["latest_data"] == "September 2026"
    country = ask("grants")
    assert country["results"][0]["amount_nzd"] == 32691503 and len(country["results"]) == 12 and "warnings" not in country["meta"]
    assert ask("grants", "--item", "emergency")["results"][0]["grants"] == 4635
    kinds = ask("grants", "--by", "type", "--item", "SNG", "--quarter", "2025-09")["results"]
    assert kinds[0]["type"] == "Special Needs Grant (SNG)" and kinds[0]["quarter"] == "September 2025"
    trend = ask("grants", "--region", "Wellington", "--item", "total", "--trend")
    assert [r["quarter"] for r in trend["results"]] == ["December 2023", "March 2024", "September 2025", "June 2026", "September 2026"]
    assert "Kāpiti" in trend["meta"]["warnings"][0]
    assert any("emergency housing" in w for w in ask("grants", "--region", "bop", "--item", "other")["meta"]["warnings"])


def check_other_commands() -> None:
    rows = ask("regions", "--item", "electricity")["results"]
    assert [r["region"] for r in rows] == ["Auckland", "Bay of Plenty", "Wellington", "Other regions"] and rows[1]["grants"] == 498
    assert ask("supplementary", "--region", "bay of plenty")["results"][0]["people"] == 11541
    relief = ask("civil-defence")["results"]
    assert relief[0]["payments"] == 0 and relief[0]["amount_nzd"] == 0  # published zeroes
    # A region's Civil Defence figure leaves out national units, which made most payments after Cyclone Gabrielle.
    many = edit("Other regions", "Payments granted", 2, "122013")
    storm = ask("civil-defence", "--region", "Wellington", "--trend", change=many)
    assert "122,013 payments" in storm["meta"]["warnings"][-1] and "December 2023" in storm["meta"]["warnings"][-1]
    assert "warnings" not in ask("civil-defence", "--region", "Wellington", change=many)["meta"]  # none in the newest quarter
    assert "warnings" not in ask("civil-defence", "--trend")["meta"]
    assert ask("options")["results"][0]["last_quarter"] == "September 2026"


def check_odd_cells() -> None:
    hidden = ask("grants", "--region", "bop", "--item", "health", change=edit("BOP", "Health Related", -1, "S"))["results"][0]
    assert hidden["grants"] is None and hidden["grants_withheld"] == "suppressed" and hidden["amount_nzd"] is not None
    bad = ask("grants", "--region", "Auckland", change=edit("Auckland", "Food", -1, "see note"))
    assert len(bad["results"]) == 11 and bad["results"][0]["grants"] is None and bad["results"][0]["grants_withheld"] == "unreadable"
    assert bad["meta"]["partial"] and bad["meta"]["skipped"] == 1 and any("see note" in w for w in bad["meta"]["warnings"])

    def rename(cells):
        for row in cells["regional"]["BOP"]:
            if len(row) > 1 and row[1].startswith("Hardship assistance granted"):
                row[1] = "Something else"
    left = ask("regions", "--item", "food", change=rename)
    assert len(left["results"]) == 3 and left["meta"]["partial"] and any("Bay of Plenty left out" in w for w in left["meta"]["warnings"])
    ask("grants", "--region", "bop", change=rename, expected=6)
    assert "MSD may have changed" in ask("grants", today=date(2027, 9, 1))["meta"]["warnings"][0]


def check_input() -> None:
    for args in (("grants", "--region", "Hamilton"), ("grants", "--item", "pets"), ("grants", "--quarter", "Sep-20"), ("grants", "--quarter", "soon"),
                 ("grants", "--trend", "--quarter", "Sep-26"), ("grants", "--region", ""), ("regions", "--region", "Auckland"), ()):
        ask(*args, expected=2)
    check_failures(INDEX, "grants")
    ask("grants", extra={NATIONAL: base.nzfetch.Blocked("HTTP 403")}, expected=4)
    ask("grants", extra={NATIONAL: b"<html>sorry</html>"}, expected=6)


def check_regression() -> None:
    def missing(cells):
        for row in cells["regional"]["BOP"]:
            if len(row) > 1 and row[1] == "Assistance reason":
                row[-1] = ""
    result = ask("regions", "--item", "food", change=missing)
    assert result["meta"]["partial"] and len(result["results"]) == 3
    assert "warnings" in result["meta"] and "warnings" not in result
    broken = edit("Other regions", "Food", -1, "S")
    assert "national units" in ask("grants", "--region", "Auckland", "--item", "food", change=broken)["meta"]["warnings"][0]
    ask("grants", "--quarter", "2026-09-31", expected=2)


def check_all() -> None:
    check_regression()
    for check in (check_grants, check_other_commands, check_odd_cells, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
