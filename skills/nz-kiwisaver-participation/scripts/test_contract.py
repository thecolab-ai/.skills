#!/usr/bin/env python3
"""Offline checks of the KiwiSaver participation figures against the real cells of four sheets."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from ird_checks import ask, changed, source_checks  # noqa: E402

NAME = "annual-kiwisaver-stats.xlsx"


def check_fixture() -> None:
    reply = ask("rates")
    assert {r["rate"]: r["members"] for r in reply["results"]} == {
        "3%": 185949, "3.5%": 1180164, "4%": 347932, "6%": 152400, "8%": 109149, "10%": 132335, "No contribution": 1360328}
    assert reply["results"][0]["period"] == "year ended 30 June 2026" and reply["meta"]["latest_data"] == "2026-06-30"
    assert any("From 1 April 2026" in note for note in reply["meta"]["source_notes"])
    for name in ("3.5%", "3.5", "3.50 %"):
        assert [r["members"] for r in ask("rates", "--rate", name)["results"]] == [1180164], name
    assert [r["members"] for r in ask("rates", "--rate", "none", "--from", "2025")["results"]] == [1307955, 1360328]
    # The 3.5% rate began in 2026. Earlier years have no figure, which is not a zero.
    empty = ask("rates", "--rate", "3.5%", "--year", "2025")
    assert empty["results"] == [] and "may not have existed" in empty["meta"]["empty_reason"]

    row, = ask("contributed")["results"]
    assert (row["members"], row["contributed"], row["contributed_percent"], row["did_not_contribute"]) == (3546055, 2340767, 66.01, 1205288)
    assert len(ask("contributed", "--from", "2021")["results"]) == 6

    row, = ask("government")["results"]
    assert (row["full"], row["partial"], row["none"], row["total"]) == (1589672, 496225, 1382360, 3468257)
    for age, group in (("30", "30"), ("12", "< 16"), ("16", "16"), ("65", "65"), ("66", "66+"), ("81", "66+")):
        assert [r["group"] for r in ask("government", "--age", age)["results"]] == [group], age
    child, = ask("government", "--age", "12")["results"]
    assert child["full"] is None and child["none"] == 109422
    for income, group in (("72000", "$70,001 - $80,000"), ("0", "<= $10,000"), ("$10,000", "<= $10,000"), ("10000.50", "$10,001 - $20,000"),
                          ("180000", "$170,001 - $180,000"), ("180001", "> $180,000")):
        assert [r["group"] for r in ask("government", "--income", income)["results"]] == [group], income
    every = ask("government", "--by", "income")["results"]
    assert len(every) == 21 and every[0]["income_tax_year"] == 2025 and every[-2]["group"] == "No income info"
    assert len(ask("government", "--by", "age")["results"]) == 54
    for wrong in (["rates", "--rate", "5%"], ["rates", "--year", "2019"], ["rates", "--rate", "high"], ["government", "--age", "abc"],
                  ["government", "--age", "-1"], ["government", "--age", "30", "--income", "5"], ["government", "--by", "region"],
                  ["government", "--by", "income", "--age", "30"], ["contributed", "--year", "2020"], ["rates", "--from", "2026", "--to", "2021"]):
        ask(*wrong, expected=2)

    odd = changed(NAME, cli.RATES, {"H6": "n/a"})
    reply = ask("rates", source=odd)
    assert reply["meta"]["partial"] and "n/a" in reply["meta"]["skipped"][0] and len(reply["results"]) == 6
    assert not ask("rates", "--year", "2025", source=odd)["meta"]["partial"] and not ask("government", source=odd)["meta"]["partial"]
    # One unreadable cell in a total line, a group or a rate spoils that line only, and the answer says so.
    spoilt = changed(NAME, cli.BY_AGE, {"C58": "n/a", "C20": "n/a"})
    assert len(ask("rates", source=spoilt)["results"]) == 7 and ask("government", "--age", "40", source=spoilt)["results"][0]["full"] == 38025
    for question in ((), ("--age", "30")):
        lost = ask("government", *question, source=spoilt)
        assert lost["results"] == [] and lost["meta"]["partial"] and "n/a" in lost["meta"]["skipped"][0], question
    assert len(ask("government", "--by", "age", source=spoilt)["meta"]["skipped"]) == 2
    lost = ask("rates", "--rate", "3.5%", source=changed(NAME, cli.RATES, {"H5": "n/a"}))
    assert lost["results"] == [] and lost["meta"]["partial"] and "empty_reason" not in lost["meta"]
    gone = ask("contributed", source=changed(NAME, cli.CONTRIBUTED, {"C9": None}))
    assert gone["results"] == [] and gone["meta"]["partial"]
    for sheet, cells in ((cli.RATES, {"A3": "Rate"}), (cli.RATES, {"H3": "46400"}), (cli.CONTRIBUTED, {"C3": "Opted out"}),
                         (cli.BY_AGE, {"C4": "None"}), (cli.BY_AGE, {"A61": "1: Eligibility"}), (cli.BY_INCOME, {"A25": None})):
        ask("rates", source=changed(NAME, sheet, cells), expected=6)
    source_checks(("rates",), NAME)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
