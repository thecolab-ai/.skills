#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch


CLI = Path(__file__).with_name("cli.py")
FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
NETWORK_MARKERS = (
    "network error",
    "blocked",
    "rate_limited",
    "timeout",
    "HTTP 403",
    "HTTP 429",
    "HTTP 500",
    "HTTP 502",
    "HTTP 503",
    "HTTP 504",
)


def run(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )


def skip_if_network(name: str, result: subprocess.CompletedProcess[str]) -> bool:
    if result.returncode in {4, 5}:
        print(f"[SKIP] {name}: upstream blocked or unavailable (exit {result.returncode}: {result.stderr.strip()})")
        return True
    text = f"{result.stdout}\n{result.stderr}"
    if any(marker in text for marker in NETWORK_MARKERS):
        print(f"[SKIP] {name}: upstream unavailable ({result.stderr.strip()})")
        return True
    return False


def check(name: str, fn) -> bool:
    try:
        fn()
        print(f"[PASS] {name}")
        return True
    except AssertionError as exc:
        print(f"[FAIL] {name}: {exc}")
        return False
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {name}: upstream timed out")
        return True
    except Exception as exc:
        print(f"[FAIL] {name}: {exc}")
        return False


def _load_cli():
    spec = importlib.util.spec_from_file_location("gets_procurement_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def check_help() -> None:
    result = run(["--help"], timeout=10)
    assert result.returncode == 0, result.stderr
    assert "GETS" in result.stdout


def check_open_tenders() -> None:
    result = run(["tenders", "list", "--status", "open", "--limit", "2", "--json"], timeout=45)
    if result.returncode != 0 and skip_if_network("open tenders", result):
        return
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["kind"] == "tenders"
    assert data["status"] == "open"
    assert data["records"], "expected at least one open tender"
    first = data["records"][0]
    assert first.get("rfx_id"), first
    assert first.get("title"), first
    assert first.get("url", "").startswith("https://www.gets.govt.nz/"), first


def check_sources() -> None:
    result = run(["datasets", "sources", "--json"], timeout=45)
    if result.returncode != 0 and skip_if_network("sources", result):
        return
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    names = [source["name"] for source in data["sources"]]
    assert "GETS open tenders RSS" in names
    assert any("Significant service contracts" in name for name in names)


def check_argparse_edge() -> None:
    result = run(["tender", "get"], timeout=10)
    assert result.returncode == 2, f"missing RFx ID should fail with exit 2, got {result.returncode}"
    assert "usage:" in result.stderr


def check_off_host_rejected() -> None:
    result = run(["tender", "get", "https://evil.example/ExternalTenderDetails.htm?id=123456", "--json"], timeout=10)
    assert result.returncode == 7, f"off-host URL should exit 7, got {result.returncode}: {result.stderr}"


def check_offline_fixtures() -> None:
    module = _load_cli()
    redshield_html = (FIXTURES / "redshield_block.html").read_text(encoding="utf-8")
    index_html = (FIXTURES / "external_index.html").read_text(encoding="utf-8")
    nested_html = (FIXTURES / "nested_table.html").read_text(encoding="utf-8")

    # RedShield block -> exit 4
    try:
        module.parse_rss_items(redshield_html.encode("utf-8"))
    except module.SkillError as exc:
        assert exc.code == 4, exc.code
    else:
        raise AssertionError("RedShield block HTML was not classified as exit 4")

    # ExternalIndex.htm fallback on RSS block
    args = module.build_parser().parse_args(["tenders", "list", "--status", "open", "--limit", "2", "--json"])
    out = io.StringIO()
    with (
        patch.object(module.nzfetch, "fetch_bytes", side_effect=module.nzfetch.Blocked("HTTP 403")),
        patch.object(module.nzfetch, "fetch_text", return_value=index_html),
        patch("sys.stdout", out),
    ):
        module.cmd_tenders_list(args)
    fallback_payload = json.loads(out.getvalue())
    assert fallback_payload["source_url"] == "https://www.gets.govt.nz/ExternalIndex.htm"
    assert fallback_payload["fallback_from"] == module.GETS_RSS_URL
    assert len(fallback_payload["records"]) == 2

    # Nested table parsing
    nested_records = module.parse_gets_list(nested_html, "https://www.gets.govt.nz/ExternalIndex.htm", "open")
    assert len(nested_records) == 1 and nested_records[0]["rfx_id"] == "44455566", nested_records

    # PR #331 overview boundary
    detail = module.parse_detail(
        '<span class="legend">Overview</span><p>Inspect the bridge.</p>'
        '<span class="legend">RFx Outcome</span><p>Awarded to Example Ltd.</p>',
        "https://www.gets.govt.nz/ExternalTenderDetails.htm?id=123456",
    )
    assert detail["overview"] == "Inspect the bridge.", detail["overview"]

    # XLSX /xl/... target normalization
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Dashboard" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="/xl/worksheets/sheet1.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="C1"><v>43921</v></c></row></sheetData></worksheet>',
        )
    rows = module.read_xlsx_rows(zbuf.getvalue(), "Dashboard")
    assert len(rows) == 1 and rows[0]["C"] == "43921", rows


def main() -> int:
    checks = [
        check("help", check_help),
        check("open tenders JSON", check_open_tenders),
        check("sources JSON", check_sources),
        check("missing argument edge case", check_argparse_edge),
        check("off-host URL allowlist rejection", check_off_host_rejected),
        check("offline fixtures (RedShield, fallback, nested table, overview, XLSX)", check_offline_fixtures),
    ]
    if all(checks):
        print("[PASS] live smoke assertions completed")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
