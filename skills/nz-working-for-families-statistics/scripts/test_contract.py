#!/usr/bin/env python3
"""Offline checks of the Working for Families figures against the real cells of Inland Revenue's workbook."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from ird_checks import ask, changed, source_checks  # noqa: E402

NAME = "working-for-families-statistics.xlsx"


def values(*args: str) -> list:
    return [row["value"] for row in ask("figures", *args)["results"]]


def check_fixture() -> None:
    reply = ask("figures")
    reply_all = reply["results"]
    assert [(r["measure"], r["value"], r["unit"]) for r in reply["results"]] == [
        ("families", 336.5, "thousand families"), ("average", 9828, "NZD a year per family receiving that credit"),
        ("entitlement", 3308, "NZD millions"), ("children", 661.4, "thousand children")]
    assert reply["results"][0]["period"] == "tax year ended 31 March 2025" and reply["meta"]["latest_data"] == "2025-03-31"
    for name in ("BSTC", "best start", "Best Start Tax Credit"):
        assert values("--measure", "families", "--credit", name) == [137.6], name
    assert values("--measure", "average", "--credit", "IWTC", "--year", "2017") == [2908.48]  # stored as an unrounded division
    assert values("--measure", "families", "--from", "2023") == [337.7, 330.6, 336.5]
    assert len(values("--measure", "family-size")) == 7 and values("--measure", "families", "--year", "2001") == [300.1]
    revised, = ask("figures", "--measure", "families", "--year", "2024")["results"]
    assert revised["revision"] == "revised in this edition"
    # A credit that has ended is printed as '-'. That is not a zero.
    ended, = ask("figures", "--measure", "families", "--credit", "Child Tax Credit")["results"]
    assert ended["value"] is None and "'-'" in ended["not_published"]
    empty = ask("figures", "--measure", "children", "--year", "2010")
    assert empty["results"] == [] and "2020" in empty["meta"]["empty_reason"]

    band, = ask("income", "--income", "72000")["results"]
    assert (band["band"], band["families"], band["entitlement"], band["ftc"], band["iwtc"], band["bstc"]) == ("$70,001 - 75,000", 12050, 111.2, 56.3, 43.8, 11.1)
    for income, name in (("75000", "$70,001 - 75,000"), ("75000.50", "$70,001 - 75,000"), ("75001", "$75,001 - 80,000"), ("$250,000", "$180,000+"), ("1", "$0.01-5,000")):
        assert [r["band"] for r in ask("income", "--income", income)["results"]] == [name], income
    total, = ask("income", "--band", "total")["results"]
    assert total["families"] == 336500 and total["entitlement"] == 3307
    every = ask("income")["results"]
    assert len(every) == 40 and every[-2]["band"] == "Rounding adjustment" and every[-1]["band"] == "All entitled families"
    for wrong in (["figures", "--year", "1999"], ["figures", "--credit", "benefit"], ["figures", "--measure", "children", "--credit", "FTC"],
                  ["figures", "--year", "2024", "--from", "2020"], ["figures", "--from", "2024", "--to", "2020"], ["figures", "--year", ""],
                  ["income", "--year", "2010"], ["income", "--income", "lots"], ["income", "--income", "0"], ["income", "--band", "x"],
                  ["income", "--income", "5", "--band", "total"]):
        ask(*wrong, expected=2)
    assert len(ask("options")["results"]) == 5

    # An unreadable cell is left out and named, if it is part of the answer. Otherwise it is counted.
    odd = changed(NAME, cli.DATA, {"H28": "tbc"})
    reply = ask("figures", source=odd)
    assert reply["meta"]["partial"] and "tbc" in reply["meta"]["skipped"][0] and len(reply["results"]) == 3
    assert not ask("figures", "--year", "2024", source=odd)["meta"]["partial"]
    # One unreadable cell in the total line, or in one band, spoils that line only.
    odd = changed(NAME, cli.INCOME, {"AZ49": "n/a", "AZ24": "n/a"})
    assert ask("figures", source=odd)["results"] == reply_all and ask("income", "--income", "90000", source=odd)["results"][0]["families"] == 9480
    for question in (("--band", "total"), ("--income", "72000")):
        lost = ask("income", *question, source=odd)
        assert lost["results"] == [] and lost["meta"]["partial"] and "n/a" in lost["meta"]["skipped"][0], question
    for cells in ({"A1": "Another table"}, {"B3": "IWTC"}, {"A20": "2030"}, {"A3": None}, {"A28": None}, {"A60": "n/a"}):
        ask("figures", source=changed(NAME, cli.DATA, cells), expected=6)
    for cells in ({"A8": "2019"}, {"C9": "IWTC entitlement"}, {"A49": None}):
        ask("income", source=changed(NAME, cli.INCOME, cells), expected=6)
    source_checks(("figures", "--measure", "families"), NAME)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
