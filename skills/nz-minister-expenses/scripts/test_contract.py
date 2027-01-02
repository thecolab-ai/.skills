#!/usr/bin/env python3
"""Offline checks of nz-minister-expenses against trimmed DIA pages and workbooks."""
import json

import cli
import common
from contract_test import audit_skill
from harness import FIXTURES, SKILL, ask, bad, check_outages, fixture, good

BOOKS = "https://www.dia.govt.nz/diawebsite.nsf/Files/"
NEWEST = BOOKS + "Ministers'-Expenses-2026/$file/Executive-Expense-Dislcosure%20July-to-Sep-2026.xlsx"
CHANGE = BOOKS + "Ministers'-Expenses--2023/$file/Executive-Expense-Discosure-Oct-to-Dec-2023.xlsx"
OLDER = BOOKS + "Ministers-Expenses-June-2016/$file/Expenses-1-Apr-30-June-2016.xlsx"


def check_fixtures() -> None:
    book = {name: (FIXTURES / f"{name}.xlsx").read_bytes() for name in ("2026-09", "2023-12", "2016-06")}
    pages = {cli.RECENT: fixture("recent.html"), cli.EARLIER: fixture("earlier.html"),
             NEWEST: book["2026-09"], CHANGE: book["2023-12"], OLDER: book["2016-06"]}

    bad(["totals"], {**pages, cli.RECENT: pages[cli.RECENT].replace(".xlsx", ".zip", 1)}, 6, "2026-09")
    from unittest.mock import patch
    sheets = cli.sheets(book["2026-09"])
    row = sheets[1][1][3]["cells"]
    for column in range(4, 10):
        row[column] = "-"
    with patch.object(cli, "sheets", return_value=sheets):
        people = good(["ministers"], pages)["results"]
        assert people[0]["name"].endswith("Luxon") and len(people[0]["no_figure"]) == 6
        assert people[1]["party"] == "National"

    # The file name is misspelt and the figures are on the second sheet.
    luxon = good(["minister", "Luxon"], pages)
    row = luxon["results"][0]
    assert (row["domestic_air_travel"], row["surface_travel"], row["internal_subtotal"]) == (10564.03, 38803.46, 51783.68)
    assert (row["international_travel"], row["party"], row["period_end"]) == (35655.82, "National", "2026-09-30")
    assert luxon["meta"]["source_url"] == NEWEST and luxon["meta"]["currency"] == "NZD"
    assert luxon["meta"]["latest_data"] == "2026-09" and not luxon["meta"]["partial"]
    noted = good(["minister", "Penk"], pages)["results"][0]
    assert noted["note_letters"] == ["C"] and "13 August 2026" in noted["notes"][0]

    totals = good(["totals"], pages)["results"]
    assert totals[-1]["whole_executive"] and totals[-1]["internal_subtotal"] == 1060585.34
    assert [item["party"] for item in totals] == ["National", "Act", "NZ First", None]
    assert {item["party"] for item in good(["ministers", "--party", "nzfirst"], pages)["results"]} == {"NZ First"}

    # A change of government gives one file two tables, each with its own dates and notes.
    late = good(["ministers", "--ending", "2023-12"], pages)["results"]
    assert {item["period_start"] for item in late} == {"2023-10-01", "2023-11-27"}
    nash = next(item for item in late if "Nash" in item["name"])
    assert nash["international_travel"] == 4330 and "residual" in nash["notes"][0]
    assert not any("Ardern" in item["name"] for item in late)  # a hidden row of zeros

    # An older file has a party column, dashes and words in place of figures.
    key = good(["minister", "john", "key", "--ending", "2016-06"], pages)["results"][0]
    assert key["wellington_accommodation"] is None
    assert key["no_figure"] == {"wellington_accommodation": "Allocated Crown Owned Property"}
    assert key["international_travel"] == 108933 and key["note_letters"] == ["B"]
    dunne = good(["minister", "dunne", "--ending", "2016-06"], pages)["results"][0]
    assert "add to" in dunne["check"]

    # Someone who is not a minister that quarter is an answer, with the names that are listed.
    nobody = good(["minister", "Hipkins"], pages)
    assert nobody["results"] == [] and "Hon Nicola Willis" in nobody["meta"]["listed_names"]

    bad(["ministers", "--party", "Greens"], pages, 2, "not listed", "NZ First")
    bad(["totals", "--ending", "2026-08"], pages, 2, "No disclosure is listed")
    bad(["totals", "--ending", "2013-06"], pages, 7, ".xls")
    for args in (["totals", "--ending", "June"], ["totals", "--last", "13"], ["minister", "'"], ["minister"]):
        bad(args, pages, 2)

    listed = good(["quarters"], pages)["results"]
    assert listed[0]["ending"] == "2026-09" and listed[0]["files"]["xlsx"] == NEWEST
    assert {item["ending"]: item["readable_here"] for item in listed}["2013-06"] is False

    # A file under the wrong quarter is named. One bad workbook of several leaves a partial answer.
    wrong = good(["totals"], {**pages, NEWEST: book["2016-06"]})["meta"]["quarters"][0]
    assert "2026-09" in wrong["conflict"] and "2016" in wrong["conflict"]
    second = next(item["files"]["xlsx"] for item in listed if item["ending"] == "2026-06")
    several = good(["totals", "--last", "2"], {**pages, second: b"not a workbook"})
    assert several["meta"]["partial"] and several["meta"]["skipped"][0]["quarter"] == "2026-06" and several["results"]
    code, text = ask(["totals", "--last", "2"], {**pages, second: b"not a workbook"}, text=True)
    assert code == 0 and "PARTIAL ANSWER" in text and "1,060,585.34" in text and NEWEST in text
    bad(["totals"], {**pages, NEWEST: b"<html>moved</html>"}, 6, "could not be read")
    bad(["totals"], {**pages, NEWEST: common.nzfetch.Blocked("403")}, 4, "network error")
    check_outages(["totals"], cli.RECENT)


if __name__ == "__main__":
    check_fixtures()
    audit = audit_skill(SKILL)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    raise SystemExit(0 if audit["ok"] else 1)
