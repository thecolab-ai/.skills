#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("mot_fleet_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_year_does_not_corrupt_decimals() -> None:
    cli = _load_cli()
    assert cli.parse_year("2024") == 2024
    assert cli.parse_year("2024.0") == 2024
    assert cli.parse_year("2024.00") == 2024
    assert cli.parse_year("20.024") is None, f"20.024 misparsed as {cli.parse_year('20.024')}"
    assert cli.parse_year("19.099") is None
    assert cli.parse_year("2024.5") is None


def test_missing_file_and_corrupt_xlsx_return_clean_errors() -> None:
    cli = _load_cli()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(["workbook", "--url", "file:///nonexistent/path/fleet.xlsx", "--json"])
    assert rc == 2, f"expected exit 2 for missing file, got {rc}"
    err = json.loads(buf.getvalue())
    assert err["status"] == "error"

    with tempfile.TemporaryDirectory() as tmp:
        bad_xlsx = Path(tmp) / "corrupt.xlsx"
        with zipfile.ZipFile(bad_xlsx, "w") as zf:
            zf.writestr("xl/workbook.xml", "<broken")
            zf.writestr("xl/_rels/workbook.xml.rels", "<Relationships/>")
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli.main(["tables", "--url", bad_xlsx.as_uri(), "--json"])
        assert rc2 == 6, f"expected exit 6 for corrupt XLSX XML, got {rc2}"
        err2 = json.loads(buf2.getvalue())
        assert err2["code"] == "invalid_xlsx"

        # Regression: damaged data inside an intact ZIP raised zlib.error instead of an error reply.
        for member in ("xl/workbook.xml", "xl/sharedStrings.xml", "xl/worksheets/sheet1.xml"):
            with zipfile.ZipFile(bad_xlsx, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="1.1" sheetId="1" r:id="rId1"/></sheets></workbook>')
                zf.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
                zf.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
                zf.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>')
                offset = zf.getinfo(member).header_offset + 30 + len(member)
            broken = bytearray(bad_xlsx.read_bytes())
            broken[offset] = 0xFF
            bad_xlsx.write_bytes(broken)
            buf3 = io.StringIO()
            with contextlib.redirect_stdout(buf3):
                rc3 = cli.main(["workbook", "--sheet", "1.1", "--url", bad_xlsx.as_uri(), "--json"])
            assert rc3 == 6 and json.loads(buf3.getvalue())["code"] == "invalid_xlsx", (member, rc3, buf3.getvalue())


def test_human_output_renders_tables_rows_and_datasets() -> None:
    cli = _load_cli()
    for payload, expected in (
        ({"status": "ok", "kind": "tables", "tables": [{"sheet": "8.4 Fleet", "row_count": 10, "years": [2024]}]}, "8.4 Fleet"),
        ({"status": "ok", "kind": "workbook_rows", "sheet": "8.4 Fleet", "row_count": 2, "rows": [["Fuel", "2024"], ["Petrol", "100"]]}, "Petrol"),
        ({"status": "ok", "kind": "datasets", "source": {"title": "MoT Annual Fleet", "source_url": cli.SOURCE_PAGE}, "workbook_discovery": {"status": "ok", "workbooks": [{"label": "2025 XLSX", "url": "https://www.transport.govt.nz/a.xlsx"}]}}, "2025 XLSX"),
    ):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.print_payload(payload, as_json=False)
        assert expected in buf.getvalue(), f"missing {expected!r} in human output:\n{buf.getvalue()}"


def test_hidden_rows_are_counted_from_the_whole_sheet() -> None:
    """Regression: the text counted only what --limit had kept, and promised that --json alone showed the rest."""
    cli = _load_cli()
    table = [["Fuel", "2024"], *[[f"Fuel {n}", str(n)] for n in range(1, 100)]]
    book = mock.Mock(sheets={"8.2a VKT": None, "8.4 Fleet": None}, source_url="file:///x.xlsx", content_type="x")
    book.rows.return_value = table
    def ask(*argv: str) -> str:
        buf = io.StringIO()
        with mock.patch.object(cli, "load_workbook", return_value=book), mock.patch.object(cli, "select_sheets", return_value=list(book.sheets)), contextlib.redirect_stdout(buf):
            assert cli.main([*argv, "--url", "file:///x.xlsx"]) == 0
        return buf.getvalue()
    for limit, note in (("25", "... 80 more rows; use --json and --limit 100 for all of them"), ("20", "... 80 more rows; use --json and --limit 100"),
                        ("5", "... 95 more rows; use --json and --limit 100"), ("100", "... 80 more rows; use --json for all of them")):
        assert note in ask("workbook", "--limit", limit), (limit, ask("workbook", "--limit", limit)[-200:])
    data = json.loads(ask("workbook", "--limit", "25", "--json"))
    assert (data["row_count"], data["rows_returned"], data["complete"]) == (100, 25, False)
    assert "... 188 more records; use --json and --limit 198" in ask("vkt", "--year", "2024", "--limit", "120")
    data = json.loads(ask("vkt", "--year", "2024", "--limit", "120", "--json"))
    assert (data["record_count"], data["records_found"], data["complete"], data["records"][-1]["sheet"]) == (120, 198, False, "8.4 Fleet")
    data = json.loads(ask("vkt", "--year", "2024", "--limit", "198", "--json"))
    assert (data["record_count"], data["complete"]) == (198, True)
    assert "No records for 1999" in ask("vkt", "--year", "1999")


def test_blocked_responses_exit_4() -> None:
    cli = _load_cli()
    blocked = cli.UpstreamBlocked("blocked HTTP 403", code="blocked", source_url=cli.SOURCE_PAGE)
    for argv in (["datasets", "--json"], ["tables", "--json"], ["vkt", "--year", "2024", "--json"]):
        buf = io.StringIO()
        with mock.patch.object(cli, "discover_workbook", side_effect=blocked), contextlib.redirect_stdout(buf):
            rc = cli.main(argv)
        assert rc == 4, f"expected exit 4 when blocked for {argv}, got {rc}"
        payload = json.loads(buf.getvalue())
        blocked_part = payload.get("workbook_discovery", payload)
        assert "nz-vehicle-register" in blocked_part["current_fleet"], f"{argv} gave no route to current fleet counts"


def test_catalogue_label_matches_blocked_source() -> None:
    skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    assert 'thecolab.health: "gated"' in skill, "a blocked source must not be labelled healthy"


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_parse_year_does_not_corrupt_decimals()
    test_missing_file_and_corrupt_xlsx_return_clean_errors()
    test_human_output_renders_tables_rows_and_datasets()
    test_hidden_rows_are_counted_from_the_whole_sheet()
    test_blocked_responses_exit_4()
    test_catalogue_label_matches_blocked_source()
    print("[PASS] contract mot-fleet-statistics-nz parse_year, XLSX errors, human output, and blocked exits")
    raise SystemExit(0)
