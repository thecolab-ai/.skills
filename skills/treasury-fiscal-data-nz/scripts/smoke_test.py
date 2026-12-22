#!/usr/bin/env python3
import io
import json
import subprocess
import sys
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))

from treasury_workbooks import (  # noqa: E402
    ComparisonError,
    compare_key_indicators,
    filter_key_indicators,
    parse_key_indicators,
    parse_publications,
    parse_resources,
    primary_forecast_publications,
    resolve_publication,
    search_appropriations,
    select_charts_workbook,
)

STAMP = "2026-07-19T00:00:00Z"
BEFU_PAGE = "https://www.treasury.govt.nz/publications/efu/budget-economic-and-fiscal-update-2026"
CATALOGUE = "https://www.treasury.govt.nz/publications/budgets/forecasts"


def col_letter(index: int) -> str:
    n = index + 1
    out = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord("A") + rem))
    return "".join(reversed(out))


def fixture_workbook(tables: dict[str, list[list[object]]]) -> bytes:
    """Build a minimal valid OOXML .xlsx archive using Python stdlib only."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(tables) + 1)
            )
            + '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        sheet_tags = []
        rel_tags = []
        for idx, (name, rows) in enumerate(tables.items(), start=1):
            sheet_tags.append(f'<sheet name="{escape(name)}" sheetId="{idx}" r:id="rId{idx}"/>')
            rel_tags.append(
                f'<Relationship Id="rId{idx}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{idx}.xml"/>'
            )
            row_xml = []
            for r_num, row in enumerate(rows, start=1):
                cells = []
                for c_idx, val in enumerate(row):
                    if val is None:
                        continue
                    ref = f"{col_letter(c_idx)}{r_num}"
                    if isinstance(val, bool):
                        cells.append(f'<c r="{ref}" t="b"><v>{1 if val else 0}</v></c>')
                    elif isinstance(val, (int, float)):
                        cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(val))}</t></is></c>')
                row_xml.append(f'<row r="{r_num}">{"".join(cells)}</row>')
            zf.writestr(
                f"xl/worksheets/sheet{idx}.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(row_xml)}</sheetData></worksheet>',
            )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(sheet_tags)}</sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(rel_tags)}</Relationships>',
        )
    return buf.getvalue()


def summary_workbook(debt_label: str, debt_values: list[float]) -> bytes:
    return fixture_workbook(
        {
            "Table 1": [
                [None, "Table 1.1 Key economic and fiscal indicators"],
                [None, "Sources: Stats NZ, the Treasury"],
                [],
                [None, None, 2025, 2026, 2027],
                [None, "Year ending 30 June ", "Actual", "Forecast", "Forecast"],
                [None, "OBEGALx ($billions)", -9.306, -13.852, -10.362],
                [None, debt_label, *debt_values],
            ]
        }
    )


def expenditure_workbook(
    year_value: object = 2027,
    amount_value: object = 33031368,
) -> bytes:
    return fixture_workbook(
        {
            "Raw Data": [
                [
                    "Department",
                    "Vote",
                    "App ID",
                    "Parent ID",
                    "Appropriation Name",
                    "Category Name",
                    "Group Type",
                    "Appropriation or Category Type",
                    "Restriction Type",
                    "Functional Classification",
                    "Amount $000",
                    "Year",
                    "Amount Type",
                    "Periodicity",
                    "Current Scope",
                    "M Number",
                    "Portfolio Name",
                ],
                [
                    "Ministry of Health",
                    "Health",
                    123,
                    123,
                    "Health services",
                    "Health services",
                    "Single",
                    "Departmental Output Expenses",
                    None,
                    "Health",
                    amount_value,
                    year_value,
                    "Main Estimates",
                    "A",
                    "Funding health services.",
                    1,
                    "Minister of Health",
                ],
            ]
        }
    )


resources = parse_resources((SKILL / "tests/fixtures/publication.html").read_text(), BEFU_PAGE, STAMP)
assert select_charts_workbook(resources)["url"].endswith("befu26-charts-data.xlsx")
assert all("#" not in resource["url"] for resource in resources)
assert all(resource["url"].rstrip("/") != BEFU_PAGE.rstrip("/") for resource in resources)

catalogue_rows = parse_publications(
    (SKILL / "tests/fixtures/catalog.html").read_text(), CATALOGUE, STAMP
)
primary = primary_forecast_publications(catalogue_rows)
assert [row["publication_kind"] for row in primary] == ["HYEFU", "BEFU"]
assert all(not row["title"].startswith("Skip") for row in primary)
hyefu = resolve_publication(catalogue_rows, "HYEFU 2025")
befu = resolve_publication(catalogue_rows, "BEFU 2026")
assert hyefu and hyefu["slug"] == "half-year-economic-and-fiscal-update-2025"
assert befu and befu["slug"] == "budget-economic-and-fiscal-update-2026"
assert resolve_publication(catalogue_rows, "made up vintage") is None

before_body = summary_workbook("Net core Crown debt ($billions)", [182.171, 196.987, 220.568])
after_body = summary_workbook("Net core Crown debt ($billions)", [182.171, 191.761, 216.481])
before = parse_key_indicators(before_body, hyefu, "https://www.treasury.govt.nz/hyefu.xlsx", STAMP)
after = parse_key_indicators(after_body, befu, "https://www.treasury.govt.nz/befu.xlsx", STAMP)
comparison = compare_key_indicators(before, after)
debt_2026 = next(row for row in comparison if row["measure"] == "Net core Crown debt" and row["period_label"] == "2026")
assert debt_2026["delta"] == -5.226 and debt_2026["unit"] == "NZD billion"
assert debt_2026["from"]["provenance"] == "Table 1!D7"
assert debt_2026["to"]["cell"] == "D7"
assert debt_2026["alignment"].startswith("exact definition")
forecast_values = filter_key_indicators(after, "net core crown debt")
assert forecast_values and forecast_values[0]["period"] == "2025-06-30"
assert forecast_values[1]["forecast_status"] == "forecast"
assert forecast_values[1]["cell"] == "D7"

mismatched = parse_key_indicators(
    summary_workbook("Net core Crown debt (% of GDP)", [41.8, 43.3, 46.0]),
    befu,
    "https://www.treasury.govt.nz/mismatch.xlsx",
    STAMP,
)
assert {row["measure"] for row in compare_key_indicators(before, mismatched)} == {"OBEGALx"}
only_debt = [[row for row in rows if row["measure_key"] == "net core crown debt"] for rows in (before, mismatched)]
try:
    compare_key_indicators(*only_debt)
except ComparisonError as exc:
    assert "Refusing to align changed definition" in str(exc)
else:
    raise AssertionError("changed fiscal definitions must fail closed")

prefu_tables = json.loads((SKILL / 'tests/fixtures/prefu-summary.json').read_text())
prefu_records = parse_key_indicators(fixture_workbook(prefu_tables),
    {'title': 'PREFU synthetic', 'url': BEFU_PAGE}, BEFU_PAGE + '/synthetic.xlsx', STAMP)
assert len(prefu_records) == 18 and all(row['sheet'] == 'Table 2' for row in prefu_records)
assert next(row for row in prefu_records if row['cell'] == 'C7')['value'] == -1.2
assert next(row for row in prefu_records if row['cell'] == 'D16')['forecast_status'] == 'actual'
assert next(row for row in prefu_records if row['cell'] == 'D7')['forecast_status'] == 'forecast'
assert next(row for row in prefu_records if row['cell'] == 'D9')['forecast_status'] == 'actual'
assert next(row for row in prefu_records if row['cell'] == 'E16')['value'] == 208.8
for broken in (
    {'Table 1': prefu_tables['Table 1']},
    {**prefu_tables, 'Table 3': prefu_tables['Table 2']},
):
    try:
        parse_key_indicators(fixture_workbook(broken), befu, BEFU_PAGE, STAMP)
    except ValueError as exc:
        assert 'one explicitly titled' in str(exc)
    else:
        raise AssertionError('wrong or duplicate key-indicator tables must fail closed')
for changed_value in ('Forecast99', 'Estimate'):
    broken = json.loads(json.dumps(prefu_tables))
    broken['Table 2'][5][3] = changed_value
    try:
        parse_key_indicators(fixture_workbook(broken), befu, BEFU_PAGE, STAMP)
    except ValueError:
        pass
    else:
        raise AssertionError('unresolved forecast-status notes must fail closed')
broken = json.loads(json.dumps(prefu_tables))
broken['Table 2'][5][4] = 'Forecast2'
try:
    parse_key_indicators(fixture_workbook(broken), befu, BEFU_PAGE, STAMP)
except ValueError as exc:
    assert 'year does not match' in str(exc)
else:
    raise AssertionError('footnoted actual year cannot migrate to another forecast column')
import cli as treasury_cli
with patch.object(treasury_cli, 'get_publications', return_value=(catalogue_rows, primary)), patch.object(sys, 'argv', ['cli.py', 'latest', '--json']):
    output = io.StringIO()
    with redirect_stdout(output):
        assert treasury_cli.main() == 0
    assert json.loads(output.getvalue())['meta']['source_url'] == CATALOGUE
print('[PASS] fixture PREFU Table 2, text numbers, split units and measure-specific actuals; wrong/ambiguous tables rejected')

appropriation_publication = {
    "title": "Budget 2026 Data: Estimates and Appropriations 2026/27",
    "url": "https://www.treasury.govt.nz/publications/data/budget-2026-data-estimates-appropriations-2026-27",
}
for vote_query in ("Health", "Vote Health"):
    matches = search_appropriations(
        expenditure_workbook(),
        vote_query,
        appropriation_publication,
        "https://www.treasury.govt.nz/expenditure.xlsx",
        STAMP,
        vote_only=True,
    )
    assert len(matches) == 1 and matches[0]["vote"] == "Health"
    assert matches[0]["value"] == 33031368
    assert matches[0]["unit"] == "NZD thousand"
    assert matches[0]["period"] == "2027-06-30"
    assert matches[0]["forecast_status"] == "main estimates"
    assert matches[0]["cell"] == "K2" and matches[0]["provenance"] == "Raw Data!K2"

# Boolean year values, non-finite/overflowing amounts, and malformed workbooks must fail closed.
try:
    search_appropriations(
        expenditure_workbook(year_value=True),
        "Health",
        appropriation_publication,
        "https://www.treasury.govt.nz/expenditure.xlsx",
        STAMP,
        vote_only=True,
    )
except ValueError as exc:
    assert "invalid year or amount" in str(exc)
else:
    raise AssertionError("boolean year value must fail closed")


def _with_raw_amount_xml(raw_v: str) -> bytes:
    src = io.BytesIO(expenditure_workbook())
    dst = io.BytesIO()
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                data = data.replace(b"<v>33031368</v>", f"<v>{raw_v}</v>".encode("utf-8"))
            zout.writestr(info, data)
    return dst.getvalue()


for bad_workbook, label in (
    (expenditure_workbook(amount_value=float("inf")), "Infinity amount"),
    (expenditure_workbook(amount_value=float("-inf")), "-Infinity amount"),
    (expenditure_workbook(amount_value=float("nan")), "NaN amount"),
    (_with_raw_amount_xml("1e400"), "overflowing numeric 1e400 amount"),
):
    try:
        search_appropriations(
            bad_workbook,
            "Health",
            appropriation_publication,
            "https://www.treasury.govt.nz/expenditure.xlsx",
            STAMP,
            vote_only=True,
        )
    except ValueError as exc:
        assert "invalid year or amount" in str(exc) or "non-finite" in str(exc), str(exc)
    else:
        raise AssertionError(f"{label} must fail closed")

with (
    patch.object(
        treasury_cli,
        "get_resources",
        return_value=[
            {
                "title": "Expenditure Data",
                "format": "xlsx",
                "url": "https://www.treasury.govt.nz/expenditure.xlsx",
            }
        ],
    ),
    patch.object(
        treasury_cli.nzfetch,
        "fetch_bytes",
        return_value=(
            _with_raw_amount_xml("1e400"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "https://www.treasury.govt.nz/expenditure.xlsx",
        ),
    ),
    patch.object(sys, "argv", ["cli.py", "vote", "Health", "--json"]),
):
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with redirect_stdout(out_buf), patch.object(sys, "stderr", err_buf):
        rc = treasury_cli.main()
    assert rc == 6, (rc, out_buf.getvalue(), err_buf.getvalue())
    assert out_buf.getvalue() == ""
    err_payload = json.loads(err_buf.getvalue())
    assert err_payload["error"] == "invalid_input_or_source_schema"

try:
    parse_key_indicators(b"not an xlsx archive", befu, BEFU_PAGE, STAMP)
except ValueError:
    pass
else:
    raise AssertionError("malformed workbook bytes must fail closed")

for bad_args in (
    ["forecast", "   ", "--json"],
    ["appropriation", "   ", "--json"],
    ["vote", "Vote ", "--json"],
):
    bad = subprocess.run(
        [sys.executable, str(SKILL / "scripts/cli.py"), *bad_args],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert bad.returncode == 2, (bad_args, bad.returncode, bad.stderr)

print("[PASS] fixture Treasury resolver, exact forecast alignment, delta, cell provenance and input validation")
print("[PASS] invalid vintages and changed definitions fail closed")
print("[PASS] catalogue navigation filtering, structured forecast values and Vote normalisation")

run = subprocess.run(
    [
        sys.executable,
        str(SKILL / "scripts/cli.py"),
        "compare",
        "--from",
        "HYEFU 2025",
        "--to",
        "BEFU 2026",
        "--limit",
        "3",
        "--json",
    ],
    capture_output=True,
    text=True,
    timeout=120,
)
if run.returncode == 0:
    payload = json.loads(run.stdout)
    assert payload["data"] and all(row["from"]["workbook_url"] for row in payload["data"])
    assert all(row["alignment"].startswith("exact definition") for row in payload["data"])
    print("[PASS] live official HYEFU 2025 to BEFU 2026 exact forecast comparison")

    checks = [
        (["latest", "--limit", "3", "--json"], "latest"),
        (["forecast", "net core crown debt", "--limit", "2", "--json"], "forecast"),
        (["vote", "Vote Health", "--limit", "2", "--json"], "vote"),
    ]
    for arguments, label in checks:
        check = subprocess.run(
            [sys.executable, str(SKILL / "scripts/cli.py"), *arguments],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert check.returncode == 0, check.stderr
        check_payload = json.loads(check.stdout)
        assert check_payload["data"], f"live {label} returned no records"
        if label == "latest":
            assert all(not row["title"].startswith("Skip") for row in check_payload["data"])
            assert all(row["publication_kind"] in {"BEFU", "HYEFU", "PREFU"} for row in check_payload["data"])
        else:
            assert all(row["period"] and row["cell"] for row in check_payload["data"])
    print("[PASS] live latest, structured forecast and Vote Health regressions")
elif run.returncode in {4, 5}:
    print(f"[SKIP] Treasury blocked/unavailable: {run.stderr.strip()}")
else:
    print(run.stderr, file=sys.stderr)
    raise SystemExit(1)
