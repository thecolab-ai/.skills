#!/usr/bin/env python3
"""Offline checks of the KiwiSaver transfer counts against the real cells of Inland Revenue's two workbooks."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402
from ird_checks import Source, ask, changed, down, source_checks, stored  # noqa: E402

ANNUAL, MONTHLY = "annual-kiwisaver-stats.xlsx", "monthly-kiwisaver-data.xlsx"


def pairs(*args: str, **kwargs) -> list[tuple]:
    return [(r.get("month") or r["year"], r["value"]) for r in ask(*args, **kwargs)["results"]]


def check_fixture() -> None:
    reply = ask("monthly")
    assert reply["results"] == [{"month": "2026-11", "period": "November 2026", "value": 16084, "unit": "transfers"}]
    assert reply["meta"]["latest_data"] == "2026-11-30" and "not a count of people" in " ".join(reply["meta"]["notes"])
    # The months before and after New Year sit in the same column of the source.
    assert pairs("monthly", "--from", "2021-12", "--to", "2022-01") == [("2021-12", 211568), ("2022-01", 27730)]
    assert "default provider review" in " ".join(ask("monthly", "--month", "2021-12")["meta"]["notes"])
    # The older file ends in June 2026 and the newer one goes on.
    assert pairs("monthly", "--from", "2026-06", "--to", "2026-08") == [("2026-06", 21757), ("2026-07", 19073), ("2026-08", 17471)]
    every = ask("monthly", "--from", "2021-07")
    assert len(every["results"]) == 65 and not every["meta"]["partial"] and len(every["meta"]["files"]) == 2
    assert pairs("monthly", "--to", "2021-08") == [("2021-07", 15437), ("2021-08", 12910)]
    assert pairs("yearly") == [(2026, 198897)] and pairs("yearly", "--from", "2012", "--to", "2013") == [(2012, 103438), (2013, 126728)]
    # The printed year is the sum of its printed months.
    for year in range(2022, 2027):
        assert sum(v for _, v in pairs("monthly", "--from", f"{year - 1}-07", "--to", f"{year}-06")) == pairs("yearly", "--year", str(year))[0][1]
    for wrong in (["monthly", "--month", "2020-01"], ["monthly", "--month", "2030-01"], ["monthly", "--month", "November"], ["monthly", "--month", "2026-13"],
                  ["monthly", "--from", "2026-05", "--to", "2026-01"], ["monthly", "--month", "2026-05", "--to", "2026-06"], ["yearly", "--year", "2011"]):
        ask(*wrong, expected=2)

    # With one file missing, the other answers and says what is missing.
    half = ask("monthly", source=Source({**stored(), MONTHLY: down()}))
    assert half["results"][0]["month"] == "2026-06" and half["meta"]["partial"] and half["meta"]["latest_data"] == "2026-06-30"
    assert ask("monthly", source=Source({**stored(), ANNUAL: down()}))["meta"]["partial"]
    ask("monthly", source=Source({MONTHLY: down(), ANNUAL: down()}), expected=5)
    # Where the files disagree, the newer one is used and the answer says so.
    other = ask("monthly", "--month", "2026-06", source=changed(MONTHLY, "Scheme Transfer", {"I10": "21800"}))
    assert other["results"][0]["value"] == 21800 and "different figures for 2026-06" in " ".join(other["meta"]["warnings"])
    odd = changed(MONTHLY, "Scheme Transfer", {"N10": "tbc"})
    late = ask("monthly", source=odd)
    assert late["results"][0]["month"] == "2026-10" and late["meta"]["partial"] and "tbc" in late["meta"]["skipped"][0]
    assert not ask("monthly", "--month", "2026-09", source=odd)["meta"]["partial"]
    gap = ask("monthly", "--from", "2026-07", source=changed(MONTHLY, "Scheme Transfer", {"K10": None}))
    assert gap["meta"]["partial"] and "2026-08" in gap["meta"]["partial_reasons"][0]
    for sheet, cells in (("Transfers 3", {"A9": "Jan"}), ("Transfers 3", {"C3": "2022"}), ("Transfers 4", {"D3": "41900"}), ("Transfers 4", {"A4": "Amount"})):
        ask("yearly", source=changed(ANNUAL, sheet, cells), expected=6)
    source_checks(("yearly",), ANNUAL)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
