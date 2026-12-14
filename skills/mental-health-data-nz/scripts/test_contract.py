#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("mental_health_data_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_docx(body_xml: str) -> bytes:
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc)
    return buf.getvalue()


def test_docx_preserves_paragraph_spacing_and_run_joining() -> None:
    cli = _load_cli()
    body = (
        "<w:tbl><w:tr>"
        "<w:tc><w:p><w:r><w:t>Total</w:t></w:r></w:p><w:p><w:r><w:t>hours</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Secl</w:t></w:r><w:r><w:t>usion</w:t></w:r></w:p></w:tc>"
        "</w:tr></w:tbl>"
    )
    _paras, tables = cli.docx_text_and_tables(_make_docx(body))
    assert tables[0][0][0] == "Total hours", f"paragraphs fused without space: {tables[0][0][0]!r}"
    assert tables[0][0][1] == "Seclusion", f"runs split within paragraph: {tables[0][0][1]!r}"


def test_inspection_payload_checks_section_95_99_label() -> None:
    cli = _load_cli()
    body = (
        "<w:p><w:r><w:t>Table 1: Compulsory treatment orders by year</w:t></w:r></w:p>"
        "<w:tbl>"
        "<w:tr><w:tc><w:p><w:r><w:t>2021/22</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2022/23</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2023/24</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:tc><w:p><w:r><w:t>9999</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>9998</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>9997</w:t></w:r></w:p></w:tc></w:tr>"
        "</w:tbl>"
        "<w:p><w:r><w:t>Table 12: Section 95 inquiries and section 99 inspections completed</w:t></w:r></w:p>"
        "<w:tbl>"
        "<w:tr><w:tc><w:p><w:r><w:t>2021/22</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2022/23</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2023/24</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:tc><w:p><w:r><w:t>2</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>3</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>4</w:t></w:r></w:p></w:tc></w:tr>"
        "</w:tbl>"
    )
    raw_docx = _make_docx(body)
    with mock.patch.object(cli, "fetch_bytes", return_value=(raw_docx, "https://www.health.govt.nz/x.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
        payload = cli.inspection_payload(SimpleNamespace(year="2023/24", timeout=5))
    assert payload["inspection_counts"] == [
        {"year": "2023/24", "section_95_inquiry_or_section_99_inspection_reports_received_or_completed": "4"}
    ], f"picked wrong 3-year table: {payload['inspection_counts']}"


def test_blocked_commands_exit_nonzero() -> None:
    cli = _load_cli()
    blocked_err = cli.UpstreamUnavailable("blocked HTTP 403", code="upstream_blocked", source_url="https://www.health.govt.nz/")
    for argv in (
        ["seclusion", "--year", "2023/24", "--json"],
        ["inpatient-inspections", "--year", "2023/24", "--json"],
        ["kpi", "get", "seclusion", "--json"],
        ["kpi", "list", "--json"],
    ):
        buf = io.StringIO()
        with mock.patch.object(cli, "fetch_bytes", side_effect=blocked_err), contextlib.redirect_stdout(buf):
            rc = cli.main(argv)
        assert rc == 4, f"expected exit 4 when blocked for {argv}, got {rc}; out={buf.getvalue()[:160]}"
        parsed = json.loads(buf.getvalue())
        assert isinstance(parsed, dict)


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_docx_preserves_paragraph_spacing_and_run_joining()
    test_inspection_payload_checks_section_95_99_label()
    test_blocked_commands_exit_nonzero()
    print("[PASS] contract mental-health-data-nz DOCX spacing, section 95/99 selection, and blocked exits")
    raise SystemExit(0)
