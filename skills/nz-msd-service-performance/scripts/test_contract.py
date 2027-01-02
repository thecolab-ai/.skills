#!/usr/bin/env python3
"""Contract and parser checks without network access, on the real text rows of chosen pages of the 2026 report."""
import copy
import json
from datetime import date
from unittest.mock import patch

import cli
from test_base import ROOT, base, check_failures, fixture, invoke
from contract_test import audit_skill

YEAR = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/corporate/annual-report/2026/index.html"
PDF = "https://www.msd.govt.nz/documents/about-msd-and-our-work/publications-resources/corporate/annual-report/2026/msd-annual-report-2026-and-ndar-2026.pdf"
PAGES = {int(k): v for k, v in json.loads(fixture("pages.json")).items()}


def ask(*args, change=None, today=date(2026, 12, 30), extra=None, **kw):
    pages = copy.deepcopy(PAGES)
    if change:
        change(pages)

    def read_pdf(_body, wanted):
        return [{"page": n, "unreadable": None, "rows": [{"y": y, "starts": s, "ends": e, "cells": [(c, None) for c in cells], "text": " | ".join(cells)} for y, s, e, cells in rows]}
                for n, rows in pages.items() if n in wanted]
    replies = {cli.INDEX: fixture("index.html"), YEAR: fixture("report-2026.html"), PDF: b"%PDF", **(extra or {})}
    with patch.object(cli.pdf_text, "read_pdf", read_pdf):
        return invoke(*args, replies=replies, today=today, **kw)


def edit(number, old, new):
    def change(pages):
        hits = [row for row in pages[number] if any(old in c for c in row[3])]
        assert hits, old
        hits[0][3] = [c.replace(old, new) for c in hits[0][3]]
    return change


def check_kpis() -> None:
    answer = ask("kpis")
    assert [r["kpi"] for r in answer["results"]] == list(range(1, 19)) and "partial" not in answer["meta"] and "warnings" not in answer["meta"]
    pay = answer["results"][6]
    assert pay["name"] == "Timeliness: End-to-end time to receive a financial benefit" and pay["standard_or_direction"] == "No more than 20 working days"
    assert [(r["year"], r["group"], r["result"]) for r in pay["results"]] == [
        ("2023/24", "All clients", "14.1"), ("2023/24", "Māori", "12.9"), ("2023/24", "Pacific", "13.9"), ("2024/25", "All clients", "14.4"), ("2024/25", "Māori", "13.1"),
        ("2024/25", "Pacific", "13.7"), ("2025/26", "All clients", "15.7"), ("2025/26", "Māori", "14.1"), ("2025/26", "Pacific", "15.2")]
    assert "first date of contact to the first date of payment" in pay["measures"] and "outside MSD's control" in pay["measures"]
    assert list(pay["notes"]) == ["Disclosure 3"] and pay["page"] == 23 and pay["url"].endswith("#page=23")
    register = answer["results"][9]  # its name and standard are printed almost touching
    assert register["name"].startswith("Timeliness: Time taken to be placed on the Public Housing Register") and register["standard_or_direction"] == "No more than 30 working days"
    assert [r["group"] for r in answer["results"][10]["results"]] == ["Providers", "Providers", "Partners"]
    words = answer["results"][13]
    assert words["described_in_words"] is True and words["results"] == [] and words["name"].startswith("Qualitative approach")
    assert ask("kpis", "--query", "overpayment debt")["results"][0]["results"][6]["result"] == "$3,109"
    none = ask("kpis", "--query", "passports")
    assert none["results"] == [] and "None of the 18" in none["meta"]["note"]


def check_measures() -> None:
    answer = ask("measures")
    cards = answer["results"][1]
    assert (cards["appropriation"], cards["previous_actual"], cards["standard"], cards["actual"]) == ("Administration of Service Cards", "97%", "90%", "93.8%")
    assert cards["measure"] == "The percentage of card entitlement assessments completed within five working days will be no less than"
    assert cards["notes"] == {"Note 2": "The timeframe is calculated from the day all information required to complete an assessment is received to the day the assessment is finalised."}
    house = next(r for r in answer["results"] if "Public Housing Register" in r["measure"])
    assert (house["previous_actual"], house["standard"], house["actual"]) == ("17 working days", "30 working days", "13 working days")
    assert house["measure"].endswith("from first requesting assistance with emergency housing will be no more than")
    policy = [r for r in answer["results"] if r["page"] == 79]
    assert [(r["previous_actual"], r["standard"], r["actual"]) for r in policy] == [
        ("4.9", "4", "3.8"), ("4.9", "4", "3.8"), ("3.46", "3.5", "3.62"), ("29%", "55%", "42%"), ("98%", "90%", "98%"), ("2.2%", "10%", "2%")]
    assert policy[2]["measure"].endswith("on a five-point scale, will be no less than") and "Quality Framework: Score 4 or higher" in policy[3]["measure"]
    egl = next(r for r in answer["results"] if r["measure"].startswith("The EGL approach"))
    assert (egl["previous_actual"], egl["standard"], egl["actual"]) == ("Not Achieved", "Achieved", "Not achieved")
    family = next(r for r in answer["results"] if r["heading"] == "Employing family members to provide care")
    assert family["previous_actual"] == "new measure" and family["actual"] == "Not yet reported"
    assert ask("measures", "--query", "service cards accurately")["results"][0]["actual"] == "96.5%"


def check_faults() -> None:
    lost = ask("measures", "--query", "service cards", change=edit(65, "Achieved 2 out of 2", "Achieved 3 out of 3"))
    assert lost["meta"]["partial"] and any("counts 3 measures and 2 were read" in w for w in lost["meta"]["warnings"])
    blank = ask("measures", "--query", "service cards", change=lambda pages: [row[3].pop() for row in pages[65] if "96.5%" in row[3]])
    assert blank["results"][0]["actual"] is None and any("A figure is missing" in w for w in blank["meta"]["warnings"])
    gap = ask("kpis", change=lambda pages: pages.pop(22))
    assert gap["meta"]["partial"] and any("KPIs not read: 4, 5, 6" in w for w in gap["meta"]["warnings"])
    ask("kpis", change=edit(23, "2025/26", "2026/27"), expected=6)
    ask("kpis", change=edit(3, "Key Performance Indicators", "Scorecard"), expected=6)
    ask("kpis", change=lambda pages: [row.__setitem__(3, ["x"]) for n in (3, 4) for row in pages[n] if "Annual Report" in " ".join(row[3])], expected=6)
    assert "Look for a newer one" in ask("kpis", today=date(2028, 2, 1))["meta"]["warnings"][0]


def check_input() -> None:
    for args in (("kpis", "--query", " "), ("measures", "--year", "2020"), ()):
        ask(*args, expected=2)
    check_failures(cli.INDEX, "kpis")
    ask("kpis", extra={PDF: base.nzfetch.Blocked("HTTP 403")}, expected=4)
    ask("kpis", extra={YEAR: "<!DOCTYPE html><html><head><title>MSD</title></head><body><p>Coming soon</p></body></html>"}, expected=6)
    assert invoke("kpis", replies={cli.INDEX: fixture("index.html"), YEAR: fixture("report-2026.html"), PDF: b"<html>sorry</html>"}, expected=6)["error"]


def check_regression() -> None:
    ask("kpis", change=edit(23, "2023/24", "2022/23"), expected=6)

    def cut(pages):
        pages[20] = [[650, [70], [420], ["We use 18 KPIs to collectively monitor progress"]]]
        del pages[26]
    missing = ask("kpis", change=cut)
    assert missing["meta"]["partial"] and "16, 17, 18" in missing["meta"]["warnings"][-1]


def check_all() -> None:
    check_regression()
    for check in (check_kpis, check_measures, check_faults, check_input):
        check()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_all()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
