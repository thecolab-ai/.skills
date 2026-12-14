#!/usr/bin/env python3
"""Smoke tests for the mental-health-data-nz skill."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(SKILL_DIR),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def check(name: str, fn, *, kind: str = "contract") -> bool:
    try:
        res = fn()
        if res == "skip":
            return True
        ok = bool(res)
        print(f"[{'PASS' if ok else 'FAIL'}] {kind} {name}")
        return ok
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {kind} {name}: {exc}")
        return False


def json_cmd(args: list[str], timeout: int = 60) -> dict:
    result = run([*args, "--json"], timeout=timeout)
    if result.returncode != 0:
        lower = (result.stderr + result.stdout).lower()
        if result.returncode in (4, 5) or any(
            token in lower for token in ("upstream_blocked", "upstream_timeout", "network error", "timed out")
        ):
            print(f"[SKIP] live {' '.join(args)}: {(result.stderr or result.stdout).strip()[:200]}")
            return {"_skipped": True}
        raise AssertionError(f"command failed: {' '.join(args)}\nstdout={result.stdout[:400]}\nstderr={result.stderr[:400]}")
    return json.loads(result.stdout)


def _load_cli():
    spec = importlib.util.spec_from_file_location("mental_health_data_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


results: list[bool] = []


def test_link_parser_fixture() -> bool:
    module = _load_cli()
    rows = module.parse_links(
        '<a href="/reports/annual.docx">Annual report</a><a href="mailto:test@example.invalid">Email</a>',
        "https://www.health.govt.nz/publications/",
    )
    assert rows == [{"url": "https://www.health.govt.nz/reports/annual.docx", "text": "Annual report"}]
    return True


results.append(check("report-link HTML parser", test_link_parser_fixture, kind="fixture"))


def test_docx_parser_fixture() -> bool:
    module = _load_cli()
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        "<w:p><w:r><w:t>Table 12: Section 95 inquiries and section 99 inspections</w:t></w:r></w:p>"
        "<w:tbl>"
        "<w:tr><w:tc><w:p><w:r><w:t>2021/22</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2022/23</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>2023/24</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:tc><w:p><w:r><w:t>2</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>3</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>4</w:t></w:r></w:p></w:tc></w:tr>"
        "</w:tbl>"
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Total</w:t></w:r></w:p><w:p><w:r><w:t>hours</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        "</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc)
    raw_docx = buf.getvalue()
    _paras, tables = module.docx_text_and_tables(raw_docx)
    assert tables[1][0][0] == "Total hours"
    with mock.patch.object(module, "fetch_bytes", return_value=(raw_docx, "https://www.health.govt.nz/x.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
        payload = module.inspection_payload(SimpleNamespace(year="2023/24", timeout=5))
    assert payload["inspection_counts"][0]["year"] == "2023/24"
    return True


results.append(check("DOCX table spacing and inspection parser", test_docx_parser_fixture, kind="fixture"))


def test_help() -> bool:
    result = run(["--help"])
    return result.returncode == 0 and "odmhas-reports" in result.stdout and "seclusion" in result.stdout


results.append(check("--help exits 0", test_help, kind="contract"))


def test_reports():
    data = json_cmd(["odmhas-reports", "--limit", "2"])
    if data.get("_skipped"):
        return "skip"
    reports = data.get("reports", [])
    return data.get("status") == "ok" and len(reports) == 2 and reports[0].get("docx_url", "").endswith(".docx")


results.append(check("odmhas-reports returns known report assets", test_reports, kind="live"))


def test_kpi_list():
    data = json_cmd(["kpi", "list"])
    if data.get("_skipped"):
        return "skip"
    ids = {item.get("id") for item in data.get("indicators", [])}
    return data.get("status") == "ok" and {"seclusion", "wait-times", "28-day-readmission"}.issubset(ids)


results.append(check("kpi list returns public indicator metadata", test_kpi_list, kind="live"))


def test_seclusion_extract():
    data = json_cmd(["seclusion", "--year", "2023"], timeout=90)
    if data.get("_skipped") or data.get("status") == "blocked":
        if not data.get("_skipped"):
            print("[SKIP] live seclusion: DOCX asset blocked or unavailable")
        return "skip"
    return (
        data.get("status") == "ok"
        and data.get("seclusion_summary")
        and any(row.get("measure") == "Number of people secluded in all services" for row in data["seclusion_summary"])
    )


results.append(check("seclusion extracts DOCX summary rows", test_seclusion_extract, kind="live"))


def test_edge_unknown_year() -> bool:
    result = run(["seclusion", "--year", "1999", "--json"])
    return result.returncode != 0 and "unknown_year" in result.stdout


results.append(check("seclusion rejects unknown year", test_edge_unknown_year, kind="contract"))


def test_inpatient_inspections():
    data = json_cmd(["inpatient-inspections", "--year", "2023"], timeout=90)
    if data.get("_skipped") or data.get("docx", {}).get("status") == "blocked":
        if not data.get("_skipped"):
            print("[SKIP] live inpatient-inspections: DOCX asset blocked or unavailable")
        return "skip"
    return data.get("status") == "ok" and data.get("inspection_and_district_inspector_sources") and data.get("inspection_counts")


results.append(check("inpatient-inspections returns counts and source links", test_inpatient_inspections, kind="live"))


if all(results):
    raise SystemExit(0)

print(f"{results.count(False)} test(s) failed.")
raise SystemExit(1)
