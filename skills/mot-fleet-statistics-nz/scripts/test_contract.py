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
    test_blocked_responses_exit_4()
    test_catalogue_label_matches_blocked_source()
    print("[PASS] contract mot-fleet-statistics-nz parse_year, XLSX errors, human output, and blocked exits")
    raise SystemExit(0)
