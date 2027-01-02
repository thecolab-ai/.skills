#!/usr/bin/env python3
"""Offline checks of the gambling figures against a trimmed copy of the real table."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402
from figurenz_checks import ask, common_checks  # noqa: E402


def check_fixture() -> None:
    reply = ask("figures")
    assert {r["type"]: r["value"] for r in reply["results"]} == {
        "Total Gambling Operators": 2708.130635, "Gaming Machines (outside casinos)": 1015.358561,
        "NZ Lotteries Commission": 754.261, "Casinos": 545.124093, "TAB New Zealand": 393.386981}
    assert {r["measure"] for r in reply["results"]} == {"Expenditure"} and {r["unit"] for r in reply["results"]} == {"NZD millions"}
    assert reply["meta"]["defaults_used"] == {"measure": "Expenditure"} and reply["meta"]["latest_data"] == "2025-06-30"
    for words, value in (("pokies", 1015.358561), ("Lotto", 754.261), ("TAB", 393.386981), ("casinos", 545.124093), ("total", 2708.130635)):
        assert [r["value"] for r in ask("figures", "--type", words)["results"]] == [value], words
    span = ask("figures", "--type", "pokies", "--from", "2024")["results"]
    assert [r["year"] for r in span] == [2024, 2025]
    assert [r["value"] for r in ask("figures", "--type", "tab", "--measure", "dividends")["results"]] == [2443.372409]
    for name in ("TAB", "TAB New Zealand", "racing"):  # its prizes have a name of their own at the source
        assert [r["value"] for r in ask("figures", "--type", name, "--measure", "prizes")["results"]] == [2443.372409], name
    listed = ask("figures", "--measure", "prizes")
    assert "TAB New Zealand" not in {r["type"] for r in listed["results"]} and "Prizes (dividends)" in " ".join(listed["meta"]["notes"])
    assert len(ask("figures", "--type", "lotto", "--measure", "all")["results"]) == 3
    # Casinos publish no turnover: an empty answer that says so, not a zero.
    empty = ask("figures", "--type", "casinos", "--measure", "turnover")
    assert empty["results"] == [] and "not the same as zero" in empty["meta"]["empty_reason"] and not empty["meta"]["partial"]
    for wrong in (["--type", "bingo"], ["--measure", "profit"]):
        ask("figures", *wrong, expected=2)
    common_checks("figures", "--type", "Casinos", "--measure", "Expenditure", "--year", "2025")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
