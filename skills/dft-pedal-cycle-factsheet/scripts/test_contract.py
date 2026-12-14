#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import io
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
import factsheet  # noqa: E402
from provenance import (  # noqa: E402
    add_spatial_arguments,
    error_envelope,
    geojson_envelope,
    parse_bbox,
    provenance,
    result_envelope,
)

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "pedal-cycle-sample.ods"
DATA_COMMAND = ("tables", "--fixture", str(FIXTURE), "--sheet", "Table_1")


def check_table_fixture(payload: dict) -> None:
    result = payload["results"][0]
    assert result["publication"] == "Pedal cycle road safety factsheet, Great Britain, 2025"
    assert result["read"] == "fixture"
    assert "Table_1" in result["worksheets"]
    table = next(sheet for sheet in result["sheets"] if sheet["name"] == "Table_1")
    assert "pedal cycle billion vehicle miles" in table["title_units"]
    assert table["max_column"] < 20
    assert any(header["header"] == "Pedal cyclists (%)" and header["unit"] == "%" for header in table["headers"])
    assert any(cell["value"] == "134" and cell["display"] == "134" for cell in result["numeric_preview"])
    assert any(cell["value"] == "2.59" and cell["display"] == "3" for cell in result["numeric_preview"])
    assert any(cell["kind"] == "percent_text" and cell["text"] == "2.3%" and cell["unit"] == "%" for cell in result["semantic_preview"])
    assert any(cell["kind"] == "missing" and cell["text"] == "[x]" for cell in result["semantic_preview"])
    assert any(cell["kind"] == "note_marker" and cell["text"] == "[note 1]" for cell in result["semantic_preview"])
    assert payload["meta"]["latest_data"] == "30th July 2026"
    assert payload["meta"]["licence"] == "Open Government Licence v3.0 except where otherwise stated"


def check_provenance_contract() -> None:
    cli = Path(__file__).with_name("cli.py")
    cases = (
        ((*DATA_COMMAND, "--json"), 0),
        (("--thecolab-invalid-option", "--json"), 2),
    )
    for arguments, expected_code in cases:
        completed = subprocess.run(
            [sys.executable, str(cli), *arguments],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert completed.returncode == expected_code, completed.stderr
        assert not completed.stderr, completed.stderr
        payload = json.loads(completed.stdout)
        meta = payload["meta"]
        assert meta["source_url"] and meta["publisher"]
        assert meta["retrieved_at"].endswith("Z")
        retrieved = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00"))
        assert retrieved.utcoffset() == timedelta(0)
        assert isinstance(payload["results"], list)
        if expected_code:
            assert payload["results"] == []
            assert payload["error"]["code"] == expected_code
            assert payload["error"]["type"] == "invalid_input"
        else:
            assert "error" not in payload
            if arguments[0] == "tables":
                check_table_fixture(payload)

    # Synthetic metadata tests do not claim a live source or a verified licence.
    meta = provenance("https://example.invalid/data", "Fixture publisher")
    assert "licence" not in meta and "latest_data" not in meta
    cached = provenance(
        "https://example.invalid/data", "Fixture publisher",
        licence="Fixture terms", latest_data="2026-09", retrieved_at="2026-10-01T01:02:03Z",
    )
    assert cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09"
    assert cached["retrieved_at"] == "2026-10-01T01:02:03Z"
    normalised = provenance(
        "https://example.invalid/data", "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    assert normalised["retrieved_at"] == cached["retrieved_at"]
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    assert result_envelope([], cached)["results"] == []
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    assert failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60"

    assert parse_bbox("174,-37,175,-36") == (174.0, -37.0, 175.0, -36.0)
    invalid_boxes = (
        "174,-37,175", "a,b,c,d", "nan,-37,175,-36", "174,-37,inf,-36",
        "175,-37,174,-36", "174,-36,175,-37", "-181,-37,175,-36",
        "174,-91,175,-36", "174,-37,181,-36", "174,-37,175,91", "174,-37,174,-36",
    )
    for invalid in invalid_boxes:
        try:
            parse_bbox(invalid)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"invalid bbox accepted: {invalid}")
    parser = argparse.ArgumentParser()
    add_spatial_arguments(parser)
    args = parser.parse_args(["--bbox", "174,-37,175,-36", "--format", "geojson"])
    assert args.bbox == (174.0, -37.0, 175.0, -36.0) and args.format == "geojson"
    assert parser.parse_args(["--bbox=-180,-90,180,90"]).bbox == (-180.0, -90.0, 180.0, 90.0)
    collection = geojson_envelope([], meta)
    assert collection == {"type": "FeatureCollection", "features": [], "meta": meta}


def _ods_bytes(content: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("mimetype")
        info.compress_type = zipfile.ZIP_STORED
        archive.writestr(info, "application/vnd.oasis.opendocument.spreadsheet")
        archive.writestr("content.xml", content)
    return buffer.getvalue()


def _base_ods_xml(extra_tables: str = "", extra_t1_rows: str = "") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
<office:body><office:spreadsheet>
<table:table table:name="Cover_sheet">
<table:table-row>
<table:table-cell office:value-type="string"><text:p>Pedal cycle road safety factsheet, Great Britain</text:p></table:table-cell>
<table:table-cell table:number-columns-repeated="16383"/>
</table:table-row>
</table:table>
<table:table table:name="Table_1">
<table:table-row><table:table-cell office:value-type="string"><text:p>Pedal cycle casualties</text:p></table:table-cell></table:table-row>
<table:table-row>
<table:table-cell office:value-type="string"><text:p>Year</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>Killed</text:p></table:table-cell>
</table:table-row>
<table:table-row>
<table:table-cell office:value-type="string"><text:p>2024</text:p></table:table-cell>
<table:table-cell office:value-type="float" office:value="134"><text:p>134</text:p></table:table-cell>
<table:table-cell table:number-columns-repeated="1024"/>
</table:table-row>
{extra_t1_rows}
</table:table>
{extra_tables}
</office:spreadsheet></office:body></office:document-content>
"""


def check_parser_and_discovery_regressions() -> None:
    cli = Path(__file__).with_name("cli.py")

    # 1. preview_truncated must reflect semantic_preview truncation (e.g. Table_4/Table_5).
    for limit, expected_truncated in ((2, True), (3, False)):
        completed = subprocess.run(
            [sys.executable, str(cli), *DATA_COMMAND, "--limit", str(limit), "--json"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        rec = json.loads(completed.stdout)["results"][0]
        assert rec["preview_truncated"] is expected_truncated, (
            f"Table_1 limit={limit}: expected preview_truncated={expected_truncated}, got {rec['preview_truncated']}"
        )

    table_4 = """<table:table table:name="Table_4">
<table:table-row><table:table-cell office:value-type="string"><text:p>Share of pedal cyclists (%)</text:p></table:table-cell></table:table-row>
<table:table-row>
<table:table-cell office:value-type="string"><text:p>Group</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>Share (%)</text:p></table:table-cell>
</table:table-row>
<table:table-row><table:table-cell office:value-type="string"><text:p>A</text:p></table:table-cell><table:table-cell office:value-type="string"><text:p>10.1%</text:p></table:table-cell></table:table-row>
<table:table-row><table:table-cell office:value-type="string"><text:p>B</text:p></table:table-cell><table:table-cell office:value-type="string"><text:p>20.2%</text:p></table:table-cell></table:table-row>
<table:table-row><table:table-cell office:value-type="string"><text:p>C</text:p></table:table-cell><table:table-cell office:value-type="string"><text:p>30.3%</text:p></table:table-cell></table:table-row>
<table:table-row><table:table-cell office:value-type="string"><text:p>D</text:p></table:table-cell><table:table-cell office:value-type="string"><text:p>39.4%</text:p></table:table-cell></table:table-row>
</table:table>"""
    sheets = factsheet.parse_ods_bytes(_ods_bytes(_base_ods_xml(extra_tables=table_4)))
    rec_t4, _ = factsheet.workbook_record(
        sheets,
        limit=2,
        sheet_name="Table_4",
        requests=[],
        factsheet_url=factsheet.FACTSHEET_URL,
        release_url=factsheet.FACTSHEET_URL,
        ods_url=None,
        read="fixture",
    )
    assert len(rec_t4["numeric_preview"]) == 0
    assert len(rec_t4["semantic_preview"]) == 2
    assert rec_t4["preview_truncated"] is True, "semantic-only sheet truncation ignored"
    rec_t4_full, _ = factsheet.workbook_record(
        sheets,
        limit=4,
        sheet_name="Table_4",
        requests=[],
        factsheet_url=factsheet.FACTSHEET_URL,
        release_url=factsheet.FACTSHEET_URL,
        ods_url=None,
        read="fixture",
    )
    assert len(rec_t4_full["semantic_preview"]) == 4
    assert rec_t4_full["preview_truncated"] is False

    # 2. Mid-row empty column repeat >= 8 must not truncate later cells, while trailing 1024/16384 empty repeats stay bounded.
    mid_and_span_rows = """
<table:table-row>
<table:table-cell office:value-type="string"><text:p>2025</text:p></table:table-cell>
<table:table-cell table:number-columns-repeated="8"/>
<table:table-cell office:value-type="float" office:value="999"><text:p>999</text:p></table:table-cell>
<table:table-cell table:number-columns-repeated="1024"/>
</table:table-row>
<table:table-row>
<table:table-cell office:value-type="string" table:number-columns-spanned="10"><text:p>Wide merged banner</text:p></table:table-cell>
<table:covered-table-cell table:number-columns-repeated="9"/>
<table:table-cell office:value-type="string"><text:p>After wide span</text:p></table:table-cell>
<table:table-cell table:number-columns-repeated="16373"/>
</table:table-row>
<table:table-row>
<table:table-cell office:value-type="string" table:number-columns-spanned="2"><text:p>Normal span</text:p></table:table-cell>
<table:covered-table-cell/>
<table:table-cell office:value-type="float" office:value="42"><text:p>42</text:p></table:table-cell>
</table:table-row>
"""
    sheets_wide = factsheet.parse_ods_bytes(_ods_bytes(_base_ods_xml(extra_t1_rows=mid_and_span_rows)))
    t1 = next(sheet for sheet in sheets_wide if sheet.name == "Table_1")
    assert any(cell.column == 10 and cell.value == "999" for cell in t1.cells), "mid-row empty repeat >= 8 truncated row"
    assert any(cell.column == 1 and cell.text == "Wide merged banner" for cell in t1.cells)
    assert any(cell.column == 11 and cell.text == "After wide span" for cell in t1.cells), "covered-table-cell repeat >= 8 truncated row"
    assert any(cell.column == 3 and cell.value == "42" for cell in t1.cells), "normal 2-col span failed"
    assert max(cell.column for cell in t1.cells) == 11

    # Overflow beyond MAX_COLUMNS via mid-row empty repeat must still fail closed (code 7).
    overflow_row = """
<table:table-row>
<table:table-cell table:number-columns-repeated="70"/>
<table:table-cell office:value-type="float" office:value="1"><text:p>1</text:p></table:table-cell>
</table:table-row>
"""
    try:
        factsheet.parse_ods_bytes(_ods_bytes(_base_ods_xml(extra_t1_rows=overflow_row)))
    except factsheet.FactsheetError as exc:
        assert exc.code == 7, exc
    else:
        raise AssertionError("cell past MAX_COLUMNS was accepted")

    # Malformed span count must fail closed (code 6).
    bad_span_row = """
<table:table-row>
<table:table-cell office:value-type="string" table:number-columns-spanned="0"><text:p>Bad</text:p></table:table-cell>
</table:table-row>
"""
    try:
        factsheet.parse_ods_bytes(_ods_bytes(_base_ods_xml(extra_t1_rows=bad_span_row)))
    except factsheet.FactsheetError as exc:
        assert exc.code == 6, exc
    else:
        raise AssertionError("zero span count was accepted")

    # 3. HTML-parsed licence check: accept inline tags/entities/whitespace & GOV.UK footer, reject comments/scripts.
    valid_pages = (
        """<html><body><h1>Pedal cycle factsheet</h1>
        <p>This publication is licensed under the terms of the&nbsp;<a href="https://example.invalid/ogl/3/">Open Government
        <span>Licence</span> v3.0</a>, except where otherwise stated.</p></body></html>""",
        """<html><body><h1>Reported road casualties: pedal cycle factsheet, 2026</h1>
        <footer>All content is available under the <a href="https://example.invalid/ogl/3/" rel="license">Open Government Licence v3.0</a>, except where otherwise stated</footer>
        </body></html>""",
    )
    for html in valid_pages:
        factsheet.assert_factsheet_page(html)

    invalid_pages = (
        """<html><body><h1>Pedal cycle factsheet</h1>
        <!-- This publication is licensed under the terms of the Open Government Licence v3.0 except where otherwise stated. -->
        </body></html>""",
        """<html><body><h1>Pedal cycle factsheet</h1>
        <script>const s = "This publication is licensed under the terms of the Open Government Licence v3.0 except where otherwise stated.";</script>
        </body></html>""",
        """<html><body><h1>Pedal cycle factsheet</h1>
        <p>This publication is licensed under the terms of the Open Government Licence v2.0 except where otherwise stated.</p>
        </body></html>""",
    )
    for html in invalid_pages:
        try:
            factsheet.assert_factsheet_page(html)
        except factsheet.FactsheetError as exc:
            assert exc.code == 6, exc
        else:
            raise AssertionError(f"invalid licence HTML accepted: {html[:80]}")

    # 4. Entrypoint URL must not pin 2025, and release-page discovery must resolve future-year factsheet links.
    assert "2025" not in factsheet.FACTSHEET_URL, f"FACTSHEET_URL pins 2025: {factsheet.FACTSHEET_URL}"
    release_html = f"""<html><body>
    <h1>Reported road casualties Great Britain: vulnerable road user factsheets</h1>
    <a href="{factsheet.FACTSHEET_URL}/reported-road-casualties-great-britain-pedestrian-factsheet-2026">Pedestrian factsheet, 2026</a>
    <a href="{factsheet.FACTSHEET_URL}/reported-road-casualties-great-britain-pedal-cycle-factsheet-2026">Reported road casualties Great Britain: pedal cycle factsheet, 2026</a>
    <a href="https://assets.publishing.service.gov.uk/media/future/Pedal_cycle_factsheet_tables.ods">Pedal cycle factsheet: data tables</a>
    </body></html>"""
    discovered = factsheet.pedal_factsheet_links(release_html, factsheet.FACTSHEET_URL)
    assert discovered == [
        f"{factsheet.FACTSHEET_URL}/reported-road-casualties-great-britain-pedal-cycle-factsheet-2026"
    ], discovered

    # 5. Fail-closed on corrupt zip CRC, non-finite numeric values, and missing worksheet.
    corrupt_zip = bytearray(_ods_bytes(_base_ods_xml()))
    with zipfile.ZipFile(io.BytesIO(corrupt_zip)) as archive:
        info = archive.getinfo("content.xml")
    corrupt_pos = info.header_offset + 30 + len("content.xml") + 5
    corrupt_zip[corrupt_pos] ^= 0xFF
    try:
        factsheet.parse_ods_bytes(bytes(corrupt_zip))
    except factsheet.FactsheetError as exc:
        assert exc.code == 6, exc
    else:
        raise AssertionError("corrupt ODS zip CRC was accepted")

    for bad_val in ("NaN", "1e999"):
        bad_num = _base_ods_xml().replace('office:value="134"', f'office:value="{bad_val}"', 1)
        try:
            factsheet.parse_ods_bytes(_ods_bytes(bad_num))
        except factsheet.FactsheetError as exc:
            assert exc.code == 6, exc
        else:
            raise AssertionError(f"non-finite numeric value accepted: {bad_val}")

    missing_sheet = subprocess.run(
        [sys.executable, str(cli), "tables", "--fixture", str(FIXTURE), "--sheet", "NoSuchTable", "--json"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert missing_sheet.returncode == 2
    assert json.loads(missing_sheet.stdout)["error"]["type"] == "invalid_input"


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_parser_and_discovery_regressions()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract", "parser_regressions"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
