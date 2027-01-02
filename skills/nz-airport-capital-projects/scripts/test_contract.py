#!/usr/bin/env python3
"""Offline checks of the workbook reader and commands against trimmed real rows."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from frame import Fail, Reply  # noqa: E402

ROWS = json.loads((SKILL / "tests/fixtures/workbook_rows.json").read_text(encoding="utf-8"))
PAGE = (SKILL / "tests/fixtures/index.html").read_text(encoding="utf-8")
WHEN = "2026-12-30T00:00:00Z"


def sheet(rows: list[list]) -> str:
    out = []
    for i, row in enumerate(rows, 1):
        cells = "".join(f'<c r="{chr(65 + j)}{i}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
                        for j, v in enumerate(row) if v is not None)
        out.append(f'<row r="{i}">{cells}</row>')
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    return f'<worksheet xmlns="{main}"><sheetData>{"".join(out)}</sheetData></worksheet>'


def workbook(database: list[list] | None = None, name: str = "Database") -> bytes:
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets><sheet name="Versions" r:id="a"/>'
                                      f'<sheet name="{name}" r:id="b"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="worksheets/sheet1.xml"/>'
                                                 '<Relationship Id="b" Target="worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{main}"/>')
        z.writestr("xl/worksheets/sheet1.xml", sheet(ROWS["versions"]))
        z.writestr("xl/worksheets/sheet2.xml", sheet(ROWS["database"] if database is None else database))
    return data.getvalue()


def ask(*argv: str, book: bytes | Exception | None = None, page: str = PAGE) -> tuple[int, dict]:
    def fake(url, hosts, **_):
        if url == cli.INDEX:
            return Reply(page.encode(), url, WHEN)
        if isinstance(book, Exception):
            raise book
        return Reply(book or workbook(), url, WHEN)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def answers() -> None:
    code, data = ask("projects", "--airport", "wlg", "--project", "SEAWALL")
    row, = data["results"]
    assert code == 0 and row["disclosure_year"] == 2025 and row["period_ending"] == "2025-03-31"
    assert (row["forecast_year"], round(row["actual_year"], 6)) == (3244.5, 5323.516774)
    assert row["line_type"] == "project" and "000" in row["units"]
    meta = data["meta"]
    assert meta["workbook"]["version"] == "1.6" and meta["workbook"]["released"] == "2026-05-07"
    assert meta["latest_data"] == "2025-03-31" and meta["partial"] is False
    assert "December-2025.xlsx" in meta["source_url"] and meta["retrieved_at"] == WHEN

    # The published blank stays null, totals only when asked for, the unused form lines never.
    _, data = ask("projects", "--year", "2025", "--totals")
    names = {r["name"]: r for r in data["results"]}
    assert names["Centralised Security Screening"]["variance_year"] is None
    assert names["Total capital expenditure"]["line_type"] == "total"
    assert "Total capital expenditure" not in {r["name"] for r in ask("projects", "--year", "2025")[1]["results"]}
    code, data = ask("projects", "--year", "all", "--project", "seawall")
    assert [r["disclosure_year"] for r in data["results"]] == [2025, 2024] and data["meta"]["skipped"] == 0

    _, data = ask("forecasts", "--project", "seawall", "--airport", "wellington")
    row, = data["results"]
    assert [y["forecast"] for y in row["years"]] == [3244.5, 5558.91]
    assert round(row["published_total"], 3) == 139836.05  # never listed as the last year's own value
    _, data = ask("forecasts", "--by", "purpose", "--totals", "--airport", "wellington")
    assert [r["line_type"] for r in data["results"]] == ["purpose", "purpose", "purpose total"]
    _, data = ask("forecasts", "--totals", "--airport", "wellington")
    assert [r["line_type"] for r in data["results"]] == ["project", "total"]
    code, data = ask("disclosures")
    assert code == 0 and data["results"][0]["airport"] == "Auckland Airport"


def forecast_dates() -> None:
    """The workbook dates Auckland's 2023 forecasts a year later than the airport's annual comparison does."""
    _, data = ask("forecasts", "--airport", "auckland", "--project", "domestic processor")
    row, = data["results"]
    assert row["date_check"] == {"matching_amounts": 4, "workbook_dates_agree": False}
    first = row["years"][0]
    assert (first["period_ending"], first["annual_comparison_period_ending"]) == ("2024-06-30", "2023-06-30")
    assert round(first["forecast"], 1) == 37004.6 and "a year away" in data["meta"]["notes"][0]
    # Too few matching amounts: say so and offer no second date.
    _, data = ask("forecasts", "--airport", "wellington", "--project", "seawall")
    assert data["results"][0]["date_check"]["workbook_dates_agree"] is None
    assert data["results"][0]["years"][0]["annual_comparison_period_ending"] is None
    assert "could not be checked" in data["meta"]["notes"][0]
    # The 2017 disclosures list the ten-year sum as an eleventh year.
    _, data = ask("forecasts", "--airport", "auckland", "--year", "2017", "--totals")
    row, = data["results"]
    assert len(row["years"]) == 10 and round(row["published_total"]) == 5250872


def empty_and_partial() -> None:
    code, data = ask("projects", "--project", "monorail")
    assert code == 0 and data["results"] == [] and data["meta"]["partial"] is False
    assert "No project line matches" in data["meta"]["notes"][0]
    code, data = ask("projects", "--year", "all", "--limit", "1")
    assert len(data["results"]) == 1 and data["meta"]["partial"] and data["meta"]["matched"] > 1
    rows = [list(r) for r in ROWS["database"]]
    odd = next(r for r in rows if r[0] == "Wellington Airport" and r[1] == "2025" and r[8] == "Southern Seawall")
    odd[12] = "n/a"
    code, data = ask("projects", "--airport", "wellington", book=workbook(rows))
    assert code == 0 and data["results"] and data["meta"]["partial"] and data["meta"]["skipped"] == 1
    assert ask("projects", "--airport", "auckland", book=workbook(rows))[1]["meta"]["partial"] is False


def failures() -> None:
    for command, section in (("projects", "6a:"), ("forecasts", "18(")):
        rows = [list(r) for r in ROWS["database"]]
        odd = next(r for r in rows if str(r[5]).startswith(section) and r[8] == "Southern Seawall" and r[1] == ("2025" if command == "projects" else "2024"))
        odd[3] = None
        code, data = ask(command, book=workbook(rows))
        assert code == 0 and data["results"] and data["meta"]["partial"]
        assert ask(command, "--project", "???")[0] == 2
    plans_only = [r for r in ROWS["database"] if not (r[0] == "Wellington Airport" and str(r[5]).startswith("6a:"))]
    _, data = ask("disclosures", book=workbook(plans_only))
    assert any("Wellington Airport: actuals not listed" in line for line in cli.show(cli.Answer(data["results"], data["meta"])))
    assert ask("projects", page=PAGE + PAGE.replace("December-2025.xlsx", "Dec-2026.xlsx"))[0] == 6

    for argv in (("projects", "--airport", "nelson"), ("projects", "--year", "2030"), ("projects", "--year", "soon"),
                 ("projects", "--limit", "0"), ("projects", "--project", ""), ("nothing",)):
        code, data = ask(*argv)
        assert code == 2 and data["results"] == [] and data["error"]["type"] == "invalid_input", argv
    assert ask("projects", page="<html></html>")[0] == 6
    assert ask("projects", book=b"<html>moved</html>")[0] == 6
    assert ask("projects", book=workbook(name="Sheet1"))[0] == 6
    assert ask("projects", book=workbook([ROWS["database"][0][:5]]))[0] == 6
    assert ask("projects", book=workbook(ROWS["database"][:1]))[0] == 6
    code, data = ask("projects", book=Fail(4, "network error: blocked", "60"))
    assert code == 4 and data["error"]["type"] == "blocked" and data["error"]["retry_after"] == "60"


def newest_workbook() -> None:
    newer = PAGE.replace("December-2025.xlsx", "December-2026.xlsx")
    assert cli.find_workbook(PAGE + newer)[0].endswith("December-2026.xlsx")
    assert cli.find_workbook(newer + PAGE)[0].endswith("December-2026.xlsx")


def fixtures() -> None:
    answers()
    forecast_dates()
    empty_and_partial()
    failures()
    newest_workbook()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
