#!/usr/bin/env python3
"""Offline checks of the repository contract, the forest tables and the failure paths."""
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
BOOK = SITE + "/assets/Monitoring-and-reporting/ERM-2026/ERM2026-figures-and-data.xlsx"
PAGES = json.loads((ROOT / "tests/fixtures/pages.json").read_text(encoding="utf-8"))
SHEETS = json.loads((ROOT / "tests/fixtures/workbook.json").read_text(encoding="utf-8"))["erm26"]


def source(change=None) -> dict:
    sheets = copy.deepcopy(SHEETS)
    if change:
        change(sheets)
    return {MONITORING: PAGES["index"].encode(), REPORT: PAGES["report"].encode(), BOOK: testkit.build(sheets)}


def newest_year() -> None:
    code, payload = testkit.call(cli.main, "removals", table=source())
    rows = {row["flow"]: row for row in payload["results"]}
    assert code == 0 and {flow: row["value"] for flow, row in rows.items()} == {"net": -7.13056365506, "planting": -7.96, "deforestation": 0.83, "inventory": -20.9774796099}
    assert {row["year"] for row in rows.values()} == {2024} and {row["basis"] for row in rows.values()} == {"measured"} and {row["unit"] for row in rows.values()} == {"MtCO2e"}
    assert rows["net"]["direction"] == "removed from the air" and rows["deforestation"]["direction"] == "emitted"
    meta = payload["meta"]
    assert meta["latest_data"] == "2024" and meta["source_url"] == BOOK and meta["report_published"] == "2026-07-22" and not meta["partial"]


def mislabelled_row_is_not_used() -> None:
    """The technical annex labels its projected afforestation row 'Measured'. Chapter 11 has the real one."""
    _, payload = testkit.call(cli.main, "removals", "--flow", "planting", "--from", "2020", table=source())
    assert [(row["year"], row["value"]) for row in payload["results"]] == [(2021, -9.68), (2022, -8.36), (2023, -7.76), (2024, -7.96)]


def projections_are_marked() -> None:
    _, payload = testkit.call(cli.main, "removals", "--flow", "net", "--from", "2024", "--projections", table=source())
    assert [(row["year"], row["basis"]) for row in payload["results"]] == [(2024, "measured")] + [(year, "projected") for year in range(2025, 2031)]
    assert payload["meta"]["latest_data"] == "2024" and any("not measurements" in w for w in payload["meta"]["warnings"])


def years_without_figures() -> None:
    code, payload = testkit.call(cli.main, "removals", "--year", "1995", table=source())
    assert code == 0 and [row["flow"] for row in payload["results"]] == ["inventory"] and any("2021 to 2024" in w for w in payload["meta"]["warnings"])
    code, payload = testkit.call(cli.main, "removals", "--year", "2060", table=source())
    assert code == 0 and payload["results"] == [] and len(payload["meta"]["warnings"]) == 4
    assert "No matching records." in testkit.text(cli.main, "removals", "--year", "2060", table=source())[1]


def one_lost_table_is_partial() -> None:
    def change(sheets):
        sheets["Chapter 11"]["18"]["B"] = "Something else"
    code, payload = testkit.call(cli.main, "removals", table=source(change))
    assert code == 0 and [row["flow"] for row in payload["results"]] == ["net", "planting", "inventory"]
    assert payload["meta"]["partial"] and payload["meta"]["skipped_count"] == 1 and "deforestation" in payload["meta"]["skipped"][0]
    code, payload = testkit.call(cli.main, "removals", "--flow", "deforestation", table=source(change))
    assert code == 6 and payload["results"] == []


def newest_report_without_data_file() -> None:
    later = SITE + "/reports-and-evidence/publications/erm2027/"
    table = source()
    table[MONITORING] += f'<a href="{later}">2027 Monitoring report: Emissions reduction</a>'.encode()
    table[later] = PAGES["report_without_data"].encode()
    code, payload = testkit.call(cli.main, "removals", table=table)
    assert code == 0 and payload["meta"]["report_url"] == REPORT and any("does not link" in w for w in payload["meta"]["warnings"])


def refusals() -> None:
    testkit.check_failures(cli.main, "removals", table=source(), first=MONITORING)
    testkit.check_failures(cli.main, "removals", table=source(), first=BOOK)
    testkit.check_bad_input(cli.main, ("removals", "--flow", "harvest"), ("removals", "--year", "2024", "--from", "2020"), ("removals", "--from", "2024", "--to", "2020"),
                            ("removals", "--year="), table=source())


def main() -> int:
    result = audit_skill(ROOT)
    if result["ok"]:
        for check in (newest_year, mislabelled_row_is_not_used, projections_are_marked, years_without_figures, one_lost_table_is_partial, newest_report_without_data_file, refusals):
            check()
            result["checks"].append(check.__name__)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def regression():
    args, first = ["removals"], MONITORING
    import common
    assert testkit.call(cli.main, *args, table={first: common.nzfetch.UnexpectedReply("HTTP 400")})[0] == 6
    data = source(lambda b: b["TechAnnex - Figures"]["573"].update(AR="#REF!"))
    code, out = testkit.call(cli.main, "removals", "--flow", "net", "--projections", table=data)
    assert code == 0 and out["meta"]["partial"] and out["meta"]["latest_data"] == "2023"
    assert out["results"][0]["year"] == 2023 and not any(x["year"] == 2024 for x in out["results"])
    data = source(lambda b: b["Chapter 11"].pop("7"))
    out = testkit.call(cli.main, "removals", "--flow", "planting", "--projections", table=data)[1]
    assert out["meta"]["partial"] and "projection" in out["meta"]["skipped"][0]
    data = source(lambda b: b["TechAnnex - Figures"]["572"].update(AS=2030) or b["TechAnnex - Figures"]["573"].update(AS=33))
    assert testkit.call(cli.main, "removals", "--flow", "net", table=data)[0] == 6


if __name__ == "__main__":
    regression()
    raise SystemExit(main())
