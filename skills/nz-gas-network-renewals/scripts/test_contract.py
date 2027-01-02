#!/usr/bin/env python3
"""Offline checks against trimmed real rows of the two gas files."""
from __future__ import annotations

import gzip
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from frame import Fail, Reply  # noqa: E402

FIXTURES = SKILL / "tests/fixtures"
GDB, GTB, PAGE = ((FIXTURES / name).read_text(encoding="utf-8") for name in ("gdb.csv", "gtb.csv", "index.html"))
WHEN = "2026-12-30T00:00:00Z"


def ask(*argv: str, gdb: str | Fail = GDB, gtb: str | Fail = GTB, page: str = PAGE) -> tuple[int, dict]:
    def fake(url, hosts, **_):
        if url == cli.INDEX:
            return Reply(page.encode(), url, WHEN)
        if url.endswith(".json"):
            return Reply(b'{"x": {"fields": [{"VERSION": "2026.11.v1", "DATE": "2026-11-19"}]}}', url, WHEN)
        body = gdb if "/GDB_" in url else gtb
        if isinstance(body, Fail):
            raise body
        return Reply(gzip.compress(body.encode()), url, WHEN)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def answers() -> None:
    code, data = ask("renewals", "--business", "powerco")
    row, = data["results"]
    assert code == 0 and row["price_basis"] == "nominal" and row["disclosure_year"] == 2026
    assert [y["period_ending"] for y in row["years"]] == ["2026-09-30", "2027-09-30"]
    assert round(row["years"][1]["forecast"], 6) == 7452.410951
    assert data["meta"]["sources"][0]["released"] == "2026-11-19" and data["meta"]["partial"] is False
    assert data["meta"]["source_url"].endswith("GDB_ID_Full_2026.11.v1.csv.gz")

    _, data = ask("renewals")
    assert {r["business"] for r in data["results"]} == {"Powerco", "GasNet", "First Gas Transmission"}
    assert data["meta"]["source_url"] == cli.INDEX and len(data["meta"]["sources"]) == 2
    _, data = ask("renewals", "--business", "powerco", "--asset", "station")
    assert {r["asset_group"] for r in data["results"]} == {"Intermediate pressure", "Medium pressure"}
    assert all(r["price_basis"] == "constant" for r in data["results"])

    _, data = ask("spending", "--business", "firstgas-transmission", "--year", "all")
    assert [(r["disclosure_year"], r["period_ending"]) for r in data["results"]] == [(2025, "2025-09-30"), (2024, None)]
    _, data = ask("spending", "--business", "firstgas-transmission", "--by", "asset")
    assert [(r["line"], r["line_type"]) for r in data["results"]] == [("Pipes", "line"), ("Asset replacement and renewal expenditure", "total")]

    _, data = ask("condition")
    by = {(r["business"], r["asset_class"]): r for r in data["results"]}
    stations = by["Powerco", "Intermediate pressure DRS"]
    assert round(stations["grade_2"], 3) == 0.198 and stations["replacement_scale"] == "proportion" and stations["graded"]
    gasnet = by["GasNet", "Intermediate pressure DRS"]
    assert gasnet["forecast_replacement_next_5_years"] == 5 and gasnet["replacement_scale"] == "percent"
    # NA is blank, never zero, and an ungraded asset is not called healthy.
    assert by["GasNet", "IP PE main pipe"]["grade_1"] is None and not by["GasNet", "IP PE main pipe"]["graded"]
    # Transmission puts the accuracy score on a separate row in other units: still one record.
    assert by["First Gas Transmission", "Offtake point"]["data_accuracy_1_to_4"] is not None
    _, data = ask("condition", "--needs-work")
    assert ("GasNet", "IP PE main pipe") not in {(r["business"], r["asset_class"]) for r in data["results"]}


def empty_and_partial() -> None:
    code, data = ask("condition", "--asset", "submarine")
    assert code == 0 and data["results"] == [] and "No asset line matches" in data["meta"]["notes"][0] and not data["meta"]["partial"]
    code, data = ask("renewals", gtb=Fail(5, "network error: timed out"))
    assert code == 0 and data["meta"]["partial"] and "transmission file missing" in data["meta"]["skipped_reasons"][0]
    code, data = ask("renewals", gdb=GDB.replace("7452.410951", "7452,41"[:4] + "x", 1))
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"] == 1 and len(data["results"]) == 3
    assert ask("condition", "--limit", "1")[1]["meta"]["partial"] is True


def failures() -> None:
    for command, damaged in (
        ("renewals", GDB.replace("2025-07-01", "broken", 1)),
        ("renewals", GDB.replace("GasNet,All,2026", "GasNet,All,NA")),
        ("condition", GDB.replace(",3,SCHEDULE 12a:", ",NA,SCHEDULE 12a:", 1)),
    ):
        code, data = ask(command, gdb=damaged)
        assert code == 0 and data["results"] and data["meta"]["partial"]
    for value in ("1.565", "0.95"):
        code, data = ask("condition", gdb=GDB.replace("No.,0.05,", f"No.,{value},", 1))
        assert code == 0 and data["meta"]["partial"] and "grade" in data["meta"]["skipped_reasons"][0]
        assert not any(r["business"] == "GasNet" and r["asset_class"] == "Intermediate pressure DRS" for r in data["results"])
    assert ask("condition", "--asset", "???")[0] == 2

    for argv in (("renewals", "--business", "genesis"), ("renewals", "--year", "2031"), ("renewals", "--year", "next"),
                 ("renewals", "--by", "asset", "--price", "nominal"), ("spending", "--limit", "0"), ("spending", "--asset", "")):
        code, data = ask(*argv)
        assert code == 2 and data["error"]["type"] == "invalid_input" and data["results"] == [], argv
    # Transmission plans before 2025 carry no dates, so no year may be guessed for them.
    code, data = ask("renewals", "--business", "firstgas-transmission", "--year", "2024")
    assert code == 6 and "no period" in data["error"]["message"]
    assert ask("renewals", page="<html></html>")[0] == 6
    assert ask("renewals", gdb=GDB.replace("SECTION", "PART", 1), gtb=GTB.replace("SECTION", "PART", 1))[0] == 6
    assert ask("renewals", "--business", "powerco", gdb="<html>")[0] == 6
    down = Fail(4, "network error: blocked", "30")
    code, data = ask("renewals", gdb=down, gtb=down)
    assert code == 4 and data["error"]["retry_after"] == "30"


def newest_release() -> None:
    newer = PAGE.replace("2026.11.v1", "2027.01.v1") + PAGE.replace("2026.11.v1", "2026.11.v2")
    assert cli.find_files(PAGE + newer)["GDB"]["version"] == "2027.01.v1"


def fixtures() -> None:
    answers()
    empty_and_partial()
    failures()
    newest_release()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
