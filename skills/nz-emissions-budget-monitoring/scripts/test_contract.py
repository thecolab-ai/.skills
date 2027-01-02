#!/usr/bin/env python3
"""Offline checks of the repository contract, the figures, the quarterly table and the failure paths."""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))

import cli  # noqa: E402
import testkit  # noqa: E402
from commission import MONITORING  # noqa: E402
from contract_test import audit_skill  # noqa: E402

SITE = "https://www.climatecommission.govt.nz"
REPORT = SITE + "/reports-and-evidence/publications/2026-monitoring-report-emissions-reduction/"
FILES = SITE + "/assets/Monitoring-and-reporting/ERM-2026/"
BOOK = FILES + "ERM2026-figures-and-data.xlsx"
QUARTERS = FILES + "Customised_QGHG_emissions_data_on_a_sector_basis-December-25-qtr.xlsx"
PAGES = json.loads((ROOT / "tests/fixtures/pages.json").read_text(encoding="utf-8"))
BOOKS = json.loads((ROOT / "tests/fixtures/workbook.json").read_text(encoding="utf-8"))


def source(change=None) -> dict:
    books = copy.deepcopy(BOOKS)
    if change:
        change(books)
    return {MONITORING: PAGES["index"].encode(), REPORT: PAGES["report"].encode(), BOOK: testkit.build(books["erm26"]), QUARTERS: testkit.build(books["qghg"])}


def budget_periods() -> None:
    code, payload = testkit.call(cli.main, "budgets", table=source())
    assert code == 0 and not payload["meta"]["partial"]
    assert [(r["from_year"], r["to_year"], r["emissions_budget"], r["recommended_by_commission"]) for r in payload["results"]] == [(2022, 2025, 72.5, 70.75), (2026, 2030, 61, 58), (2031, 2035, 48, 44.4)]
    assert payload["meta"]["source_url"] == BOOK and payload["meta"]["latest_data"] == "2026-07-22" and any("not period totals" in w for w in payload["meta"]["warnings"])


def figure_values() -> None:
    code, payload = testkit.call(cli.main, "series", "net emissions", "--figure", "2.7", "--from", "2024", "--to", "2030", table=source())
    rows = {row["series"]: row for row in payload["results"]}
    assert code == 0 and round(rows["Net emissions (projection)"]["values"]["2030"], 2) == 54.82 and rows["Net emissions (projection)"]["kind"] == "projected"
    assert list(rows["Net emissions (measured)"]["values"]) == ["2024"] and round(rows["Net emissions (measured)"]["values"]["2024"], 3) == 69.886
    assert payload["meta"]["latest_data"] == "2024" and any("not measurements" in w for w in payload["meta"]["warnings"])


def same_name_different_value() -> None:
    _, payload = testkit.call(cli.main, "series", "gross emissions measured", "--from", "2024", table=source())
    assert any("Figure 2.4 and Figure 2.7 give different values" in w for w in payload["meta"]["warnings"])


def shares_and_units() -> None:
    _, payload = testkit.call(cli.main, "series", "generation renewables", "--kind", "measured", "--from", "2024", table=source())
    row, = payload["results"]
    assert row["stored_as_fraction"] and 0.8 < row["values"]["2024"] < 0.9
    assert "2024 85.47%" in testkit.text(cli.main, "series", "generation renewables", "--from", "2024", table=source())[1]
    _, payload = testkit.call(cli.main, "series", "metered connection", "--from", "2025", table=source())
    assert len(payload["results"]) == 2 and sum("fit kWh" in w for w in payload["meta"]["warnings"]) == 2


def provisional_year() -> None:
    _, payload = testkit.call(cli.main, "series", "transport", "--figure", "2.3", "--from", "2024", table=source())
    row, = payload["results"]
    assert row["provisional_periods"] == ["2025"] and set(row["values"]) == {"2024", "2025"}


def mislabelled_rows_are_named() -> None:
    """The source labels some projected rows 'Measured'. They are left out and named, not passed on."""
    code, payload = testkit.call(cli.main, "series", "wholesale electricity price", table=source())
    assert code == 0 and payload["results"] == [] and payload["meta"]["partial"] and "row 47" in payload["meta"]["skipped"][0]


def empty_answers() -> None:
    code, payload = testkit.call(cli.main, "series", "volcano", table=source())
    assert code == 0 and payload["results"] == [] and any("No series matches" in w for w in payload["meta"]["warnings"])
    code, payload = testkit.call(cli.main, "series", "net emissions", "--figure", "2.7", "--from", "2060", table=source())
    assert code == 0 and payload["results"] == [] and any("none has values in those years" in w for w in payload["meta"]["warnings"])


def quarterly_emissions() -> None:
    code, payload = testkit.call(cli.main, "quarterly", "--last", "2", table=source())
    rows = {row["sector"]: row for row in payload["results"]}
    assert code == 0 and len(rows) == 4 and rows["Energy"]["values"] == {"2025-09": 6839.9, "2025-12": 6593.4} and rows["Energy"]["provisional_periods"] == ["2025-09", "2025-12"]
    assert payload["meta"]["latest_data"] == "2025-12" and payload["meta"]["source_url"] == QUARTERS and payload["meta"]["publisher"].startswith("Stats NZ")
    _, payload = testkit.call(cli.main, "quarterly", "--sector", "agri", "--gas", "methane", "--last", "1", table=source())
    assert [row["values"] for row in payload["results"]] == [{"2025-12": 9780.2}]
    _, payload = testkit.call(cli.main, "quarterly", "--sector", "waste", "--gas", "fluorinated gases", table=source())
    assert payload["results"] == []


def one_empty_quarterly_row() -> None:
    def change(books):
        row = books["qghg"]["Qtr emissions by sector"]["23"]
        books["qghg"]["Qtr emissions by sector"]["23"] = {column: row[column] for column in ("A", "B")}
    code, payload = testkit.call(cli.main, "quarterly", table=source(change))
    assert code == 0 and len(payload["results"]) == 3 and payload["meta"]["partial"] and "Waste" in payload["meta"]["skipped"][0]


def changed_format() -> None:
    def heading(books):
        books["qghg"]["Qtr emissions by sector"]["5"]["BN"] = "Summer 2025"

    def lost_budget(books):
        books["erm26"]["Chapter 2"]["139"]["I"] = "Something else"
    for change, command in ((heading, "quarterly"), (lost_budget, "budgets")):
        code, payload = testkit.call(cli.main, command, table=source(change))
        assert code == 6 and payload["results"] == [], command


def refusals() -> None:
    for command, address in (("budgets", MONITORING), ("budgets", BOOK), ("quarterly", QUARTERS)):
        testkit.check_failures(cli.main, command, table=source(), first=address)
    testkit.check_bad_input(cli.main, ("series",), ("series", "--figure", "99"), ("series", "x", "--from", "2024", "--to", "2020"), ("series", "x", "--from", "24"),
                            ("quarterly", "--sector", "forestry"), ("quarterly", "--gas", "helium"), ("quarterly", "--last", "0"), ("list", "--kind", "guess"), ("list", ""), table=source())


def main() -> int:
    result = audit_skill(ROOT)
    if result["ok"]:
        for check in (budget_periods, figure_values, same_name_different_value, shares_and_units, provisional_year, mislabelled_rows_are_named, empty_answers,
                      quarterly_emissions, one_empty_quarterly_row, changed_format, refusals):
            check()
            result["checks"].append(check.__name__)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def regression():
    args, first = ["budgets"], MONITORING
    import common
    assert testkit.call(cli.main, *args, table={first: common.nzfetch.UnexpectedReply("HTTP 400")})[0] == 6
    data = source()
    data[REPORT] = data[REPORT].replace(b"hero__date", b"hidden")
    code, response = testkit.call(cli.main, "series", "net emissions", table=data)
    assert code == 0 and not response["meta"].get("latest_data") and response["meta"]["warnings"]
    assert testkit.call(cli.main, "series", "x", "--from", "2024-10", "--to", "2024-02", table=source())[0] == 2
    for key in ("V", "AI", "Z"):
        data = source(lambda b: b["erm26"]["Chapter 2"]["139"].pop(key))
        assert testkit.call(cli.main, "budgets", table=data)[0] == 6
    lost = source(lambda b: b["erm26"]["Chapter 2"]["133"].update(X="#REF!"))
    assert testkit.call(cli.main, "series", "net emissions", table=lost)[1]["meta"]["partial"]
    for row, col in (("19", "A"), ("8", "B"), ("5", "BN")):
        data = source(lambda b: b["qghg"]["Qtr emissions by sector"][row].pop(col))
        assert testkit.call(cli.main, "quarterly", table=data)[0] == 6
    table = source(lambda b: b["qghg"]["Qtr emissions by sector"]["7"].pop("BN"))
    _, out = testkit.call(cli.main, "quarterly", "--sector", "energy", "--last", "2", table=table)
    assert out["meta"]["partial"] and out["results"][0]["values"] == {"2025-09": 6839.9}
    assert "2025-12" in out["meta"]["skipped"][0]


if __name__ == "__main__":
    regression()
    raise SystemExit(main())
