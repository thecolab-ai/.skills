#!/usr/bin/env python3
"""Deterministic repository and parser contract test for oia-statistics-nz."""
from __future__ import annotations

import io
import json
import sys
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
import oia_workbooks  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _minimal_xlsx_missing_is() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"/><c r="B1" t="inlineStr"><is><t>Agency</t></is></c></row>'
            "</sheetData></worksheet>",
        )
    return buf.getvalue()


def run_parser_tests() -> None:
    # 1. command_totals must not dilute weighted averages with agencies whose average/median is None,
    #    and must preserve genuine 0.0 averages instead of turning them into None.
    sample_rows = [
        {
            "OrgID": "1",
            "Agency": "Agency A",
            "Agency_Type": "Department",
            "SurveyPeriodEndDate": "2026-06-30",
            "OIA_RequestsHandled": "100",
            "OIAs_CompletedWithinTimeframe": "90",
            "OIA_average": "10.0",
            "OIA_median": "0.0",
        },
        {
            "OrgID": "2",
            "Agency": "Agency B",
            "Agency_Type": "Department",
            "SurveyPeriodEndDate": "2026-06-30",
            "OIA_RequestsHandled": "100",
            "OIAs_CompletedWithinTimeframe": "90",
            "OIA_average": "",
            "OIA_median": "",
        },
    ]
    args = cli.build_parser().parse_args(["totals", "--period", "2026-06-30", "--json"])
    with mock.patch.object(cli, "load_rows", return_value=(sample_rows, cli.CSV_URLS[0])):
        res = cli.command_totals(args)
    totals = res["totals"]
    require(
        totals["weighted_average_days"] == 10.0,
        f"weighted_average_days diluted by None agency: expected 10.0, got {totals['weighted_average_days']!r}",
    )
    require(
        totals["weighted_median_days"] == 0.0,
        f"weighted_median_days dropped 0.0 average: expected 0.0, got {totals['weighted_median_days']!r}",
    )

    # 2. Human emit() must render actual totals/records instead of 'oia-totals: n/a'.
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.emit(res, False)
    rendered = buf.getvalue()
    require("oia-totals: n/a" not in rendered and "200" in rendered and "2026 Jan-Jun" in rendered, f"human emit dropped data: {rendered!r}")

    # 3. OOXML inlineStr cell without <is> must not raise uncaught AttributeError.
    sheets = list(oia_workbooks.workbook_rows(_minimal_xlsx_missing_is()))
    require(sheets == [("Sheet1", [["", "Agency"]])], f"unexpected workbook rows: {sheets!r}")

    # 4. infer_period_from_text must recognise hyphenated filenames like oia-jan-jun-2026.xlsx.
    require(
        cli.infer_period_from_text("https://www.publicservice.govt.nz/assets/oia-jan-jun-2026.xlsx") == "2026-06-30",
        "infer_period_from_text missed hyphenated filename",
    )

    # 5. load_rows resets stale RECOVERY_WARNINGS/RECOVERY_SOURCES when normal CSV path succeeds.
    cli.RECOVERY_WARNINGS[:] = ["stale warning"]
    cli.RECOVERY_SOURCES["2025-12-31"] = ("https://www.publicservice.govt.nz/old.xlsx", "2026-01-01T00:00:00Z")
    with mock.patch.object(cli, "load_csv_rows", return_value=(sample_rows, cli.CSV_URLS[0])):
        cli.load_rows(10)
    require(not cli.RECOVERY_WARNINGS and not cli.RECOVERY_SOURCES, "load_rows leaked stale recovery state")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
