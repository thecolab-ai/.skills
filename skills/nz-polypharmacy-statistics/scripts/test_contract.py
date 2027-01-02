#!/usr/bin/env python3
"""Deterministic checks of the three national tables, the misprinted count, findings and failures."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

PAGE = saved("page.html").decode()
SITE = {cli.URL: PAGE.encode()}


def swap(old: str, new: str, times: int = 1) -> dict:
    assert old in PAGE, old
    return {cli.URL: PAGE.replace(old, new, times).encode()}


def test_aged_care_year():
    for search in ("ARC", "87.4"):
        assert ask(SITE, "findings", "--about", search)["meta"]["latest_data"] == "2024-12-31"


def test_text_can_have_a_figure_missing_from_tables():
    data = ask(SITE, "rates", "--ethnicity", "Māori", "--age", "65-74", "--medicines", "11+")
    assert not data["results"] and "findings" in data["meta"]["note"]
    assert any("10.0 percent" in x["finding"] for x in ask(SITE, "findings", "--about", "11 or more")["results"])


def test_lost_row_despite_misprint():
    start = PAGE.index("<td>Asian</td>")
    row = PAGE[PAGE.rindex("<tr", 0, start):PAGE.index("</tr>", start)+5]
    ask(swap(row, ""), "rates", "--age", "85+", "--ethnicity", "Asian", code=6)


def check_fixtures():
    test_aged_care_year()
    test_text_can_have_a_figure_missing_from_tables()
    test_lost_row_despite_misprint()
    data = ask(SITE, "rates")
    meta = data["meta"]
    assert len(data["results"]) == 44 and meta["latest_data"] == "2025-12-31" and (meta["published"], meta["page_updated"]) == ("2026-12-10", "2026-12-17")
    assert meta["edition"].endswith("released December 2026")
    five = ask(SITE, "rates", "--medicines", "5+", "--ethnicity", "all")
    assert {x["age_group"]: x["percent"] for x in five["results"]} == {"65-74": 38.1, "75-84": 56.2, "85+": 70.4, "65+": 47.8}
    assert not five["meta"]["partial"]
    one = ask(SITE, "rates", "--age", "65-74", "--ethnicity", "Maori")["results"]
    assert [(x["percent"], x["people"], x["medicines"]) for x in one] == [(47.9, 23614, "5+")]
    assert ask(SITE, "rates", "--age", "65+", "--ethnicity", "pacific", "--medicines", "11 or more")["results"][0]["percent"] == 13.1
    # The page prints 64.533 for a number of people. The share stands, and the number is not guessed.
    odd = ask(SITE, "rates", "--age", "85+", "--ethnicity", "european")
    assert odd["results"][0]["percent"] == 70.9 and odd["results"][0]["people"] is None and odd["results"][0]["people_as_printed"] == "64.533"
    assert odd["meta"]["partial"] and "misprinted" in odd["meta"]["note"]
    assert not ask(swap("64.533", "64,533"), "rates")["meta"]["partial"]
    none = ask(SITE, "rates", "--age", "85+", "--ethnicity", "Asian", "--medicines", "11+")
    assert none["results"] == [] and "no figure for that combination" in none["meta"]["note"]

    found = ask(SITE, "findings", "--about", "Triple Whammy")["results"]
    assert len(found) >= 6 and any("2.6 percent" in x["finding"] for x in found)
    assert any("87.4 percent" in x["finding"] for x in ask(SITE, "findings", "--about", "ARC")["results"])
    assert not any(x["finding"].startswith(("Table", "Figure")) for x in ask(SITE, "findings")["results"])
    assert ask(SITE, "findings", "--about", "statins")["results"] == []
    assert "38.1%" in ask(SITE, "rates", text=True) and "misprinted as '64.533'" in ask(SITE, "rates", text=True)
    for words in (("rates", "--age", "50"), ("rates", "--ethnicity", "Indian"), ("rates", "--medicines", "3"), ("rates", "--district", "Lakes"),
                  ("findings", "--about", "?"), ()):
        ask(SITE, *words, code=2)

    # One odd cell, row, column or table costs only itself.
    data = ask(swap("56.2", "tbc"), "rates", "--ethnicity", "all")
    assert len(data["results"]) == 15 and "aged 75-84" in data["meta"]["skipped_records"][0]
    assert not ask(swap("56.2", "tbc"), "rates", "--ethnicity", "Asian", "--age", "65+")["meta"]["partial"]
    ask(swap("56.2", "tbc"), "rates", "--age", "75-84", "--ethnicity", "all", "--medicines", "5+", code=6)
    data = ask(swap("Total (%)", "Overall share"), "rates", "--ethnicity", "all")
    assert len(data["results"]) == 12 and data["meta"]["partial"]
    data = ask(swap("Table 3: People", "Table 3: Adults"), "rates")
    assert len(data["results"]) == 28 and any("ethnic group table: found 0 times" in x for x in data["meta"]["skipped_records"])
    data = ask(swap("56.2", "562"), "rates", "--ethnicity", "all")
    assert "not a percentage" in data["meta"]["skipped_records"][0]
    ask(swap("<table", "<div", 9), "rates", code=6)
    ask(swap("What the data shows", "Summary", 9), "findings", code=6)
    assert "STALE" in ask(SITE, "rates", now=cli.r.datetime(2029, 6, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.URL, "rates")
    check_failures(SITE, cli.URL, "findings")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("national tables, misprinted count, findings, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
