#!/usr/bin/env python3
"""Smoke tests for the energy-hardship-nz skill.

Network-backed checks skip rather than hard-fail when public upstreams are
unavailable. Local validation and deterministic MBIE summary checks still fail
normally.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=45,
    )


def is_network_failure(result: subprocess.CompletedProcess) -> bool:
    text = (result.stderr + "\n" + result.stdout).lower()
    markers = [
        "network error",
        "timeout",
        "http 403",
        "http 429",
        "http 500",
        "http 502",
        "http 503",
        "http 504",
        "urlopen error",
    ]
    return any(marker in text for marker in markers)


def report(status: str, name: str, detail: str = "") -> str:
    if name.startswith("--help") or name.startswith("invalid month"):
        kind = "contract"
    elif name.startswith("measures 2024") or name.startswith("parser fixtures"):
        kind = "fixture"
    else:
        kind = "live"
    prefix = f"[{status}] {kind}" if status == "PASS" else f"[{status}]"
    print(f"{prefix} {name}")
    if detail:
        print(f"  {detail}")
    return status


results: list[str] = []


def test_help() -> str:
    result = run(["--help"])
    if result.returncode == 0 and "energy-hardship" in result.stdout.lower():
        return report("PASS", "--help exits 0")
    return report("FAIL", "--help exits 0", result.stderr[:240] or result.stdout[:240])


results.append(test_help())


def test_measures_2024() -> str:
    result = run(["measures", "--year-ended", "2024", "--json"])
    if result.returncode != 0:
        return report("FAIL", "measures 2024 returns JSON", result.stderr[:240])
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return report("FAIL", "measures 2024 returns JSON", str(e))
    measures = data.get("measures")
    if data.get("status") == "ok" and isinstance(measures, list) and len(measures) == 5:
        if all(isinstance(item.get("percent"), (int, float)) for item in measures):
            return report("PASS", "measures 2024 returns five numeric measures")
    return report("FAIL", "measures 2024 returns five numeric measures", result.stdout[:240])


results.append(test_measures_2024())


def test_parser_fixtures() -> str:
    import importlib.util
    import io
    import zipfile

    spec = importlib.util.spec_from_file_location("energy_hardship_cli", CLI)
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)

    # Root-relative OOXML target (/xl/worksheets/sheet1.xml) and omitted cell refs
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Codes" sheetId="1" r:id="rId1"/></sheets></workbook>')
        zf.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="/xl/worksheets/sheet1.xml"/></Relationships>')
        zf.writestr("xl/worksheets/sheet1.xml", '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c t="inlineStr"><is><t>Code</t></is></c><c t="inlineStr"><is><t>Label</t></is></c></row></sheetData></worksheet>')
    try:
        rows = cli.xlsx_rows(buf.getvalue(), "Codes")
    except Exception as exc:
        return report("FAIL", "parser fixtures: XLSX root-relative target and corrupt ZIP handling", str(exc))
    if rows != [["Code", "Label"]]:
        return report("FAIL", "parser fixtures: XLSX root-relative target and corrupt ZIP handling", f"got {rows!r}")

    # Missing workbook.xml must raise UpstreamError, not raw KeyError
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w") as zf:
        zf.writestr("dummy.txt", "x")
    try:
        cli.xlsx_rows(bad_buf.getvalue(), "Codes")
    except cli.UpstreamError:
        pass
    except Exception as exc:
        return report("FAIL", "parser fixtures: XLSX root-relative target and corrupt ZIP handling", f"wrong exc: {type(exc).__name__}: {exc}")
    else:
        return report("FAIL", "parser fixtures: XLSX root-relative target and corrupt ZIP handling", "corrupt XLSX did not fail")
    return report("PASS", "parser fixtures: XLSX root-relative target and corrupt ZIP handling")


results.append(test_parser_fixtures())


def test_burden_error_classification_fixtures() -> str:
    import argparse
    import contextlib
    import importlib.util
    import io
    import zipfile

    name = "parser fixtures: burden classifies corrupt workbook, transport, rate-limit, and block errors"
    spec = importlib.util.spec_from_file_location("energy_hardship_cli_burden", CLI)
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)

    def invoke_burden(fake_fetch, *, json_flag: bool = True) -> tuple[int, str]:
        orig_fetch = cli.nzfetch.fetch_bytes
        cli.nzfetch.fetch_bytes = fake_fetch
        buf = io.StringIO()
        args = argparse.Namespace(breakdown="income-quintile", year="2023", timeout=5, json=json_flag)
        try:
            with contextlib.redirect_stdout(buf):
                try:
                    cli.cmd_burden(args)
                except SystemExit as exc:
                    code = exc.code if isinstance(exc.code, int) else 1
                else:
                    code = 0
        finally:
            cli.nzfetch.fetch_bytes = orig_fetch
        return code, buf.getvalue()

    # 1. Corrupt XLSX codebook inside HES ZIP => source_schema_failure, exit 6
    bad_xlsx = io.BytesIO()
    with zipfile.ZipFile(bad_xlsx, "w") as zf:
        zf.writestr("dummy.txt", "not a workbook")
    hes_zip = io.BytesIO()
    with zipfile.ZipFile(hes_zip, "w") as zf:
        zf.writestr("hes-datafile.csv", "Year,Table,MsCode,CatCode,HECCode,Estimate\n2023,T1,M001,C000A,04.5.01,45.0\n")
        zf.writestr("hes-codes.xlsx", bad_xlsx.getvalue())
    hes_zip_bytes = hes_zip.getvalue()

    def fetch_corrupt_workbook(url, **_kwargs):
        if url.endswith(".zip"):
            return hes_zip_bytes, "application/zip", url
        return b"<html></html>", "text/html", url

    code, out = invoke_burden(fetch_corrupt_workbook)
    payload = json.loads(out)
    if code != 6 or payload.get("status") != "source_schema_failure" or payload.get("error") != "source_schema_failure":
        return report("FAIL", name, f"corrupt workbook: code={code} payload={payload!r}")
    code_txt, txt_out = invoke_burden(fetch_corrupt_workbook, json_flag=False)
    if code_txt != 6 or "source_schema_failure" not in txt_out:
        return report("FAIL", name, f"corrupt workbook text: code={code_txt} out={txt_out!r}")

    # 2. Transport / 5xx failure => upstream_unavailable, exit 5
    def fetch_transport_error(url, **_kwargs):
        raise cli.nzfetch.FetchError("HTTP 503 Service Unavailable")

    code, out = invoke_burden(fetch_transport_error)
    payload = json.loads(out)
    if code != 5 or payload.get("status") != "upstream_unavailable" or payload.get("error") != "upstream_unavailable":
        return report("FAIL", name, f"transport error: code={code} payload={payload!r}")

    # 3. HTTP 429 rate limiting => rate_limited, exit 4, retry_after preserved
    def fetch_rate_limited(url, **_kwargs):
        raise cli.nzfetch.RateLimited("HTTP 429 Too Many Requests", retry_after="42")

    code, out = invoke_burden(fetch_rate_limited)
    payload = json.loads(out)
    if (
        code != 4
        or payload.get("status") != "rate_limited"
        or payload.get("error") != "rate_limited"
        or payload.get("retry_after") != "42"
    ):
        return report("FAIL", name, f"rate limited: code={code} payload={payload!r}")

    # 4. Genuine WAF/Cloudflare block => blocked, exit 4
    def fetch_blocked(url, **_kwargs):
        raise cli.nzfetch.Blocked("HTTP 403 bot-challenge interstitial")

    code, out = invoke_burden(fetch_blocked)
    payload = json.loads(out)
    if code != 4 or payload.get("status") != "blocked" or payload.get("error") != "blocked" or not payload.get("blocked_reason"):
        return report("FAIL", name, f"blocked: code={code} payload={payload!r}")

    return report("PASS", name)


results.append(test_burden_error_classification_fixtures())


def test_datasets_live() -> str:
    result = run(["datasets", "--json"])
    if result.returncode != 0:
        if is_network_failure(result):
            return report("SKIP", "datasets discovers Stats NZ and EA live", result.stderr[:240])
        return report("FAIL", "datasets discovers Stats NZ and EA live", result.stderr[:240])
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return report("FAIL", "datasets discovers Stats NZ and EA live", str(e))
    by_org = {s.get("organisation"): s for s in data.get("sources", [])}
    stats = by_org.get("Stats NZ", {})
    ea = by_org.get("Electricity Authority", {})
    if stats.get("access_status") == "ok" and ea.get("access_status") == "ok" and ea.get("dashboard_embed_url"):
        return report("PASS", "datasets discovers Stats NZ and EA live")
    return report("FAIL", "datasets discovers Stats NZ and EA live", f"stats={stats.get('access_status')} ea={ea.get('access_status')} embed={ea.get('dashboard_embed_url')}")


results.append(test_datasets_live())


def test_burden_2023() -> str:
    result = run(["burden", "--breakdown", "income-quintile", "--year", "2023", "--json"])
    if result.returncode != 0:
        if is_network_failure(result):
            return report("SKIP", "burden 2023 live HES path", result.stderr[:240])
        return report("FAIL", "burden 2023 live HES path", result.stderr[:240])
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return report("FAIL", "burden 2023 live HES path", str(e))
    records = data.get("records")
    if data.get("status") == "partial" and isinstance(records, list) and records:
        if any(item.get("hec_code") == "04.5.01" for item in records):
            return report("PASS", "burden 2023 returns electricity expenditure")
    return report("FAIL", "burden 2023 returns electricity expenditure", result.stdout[:240])


results.append(test_burden_2023())


def test_disconnections_metadata() -> str:
    result = run(["disconnections", "--from", "2021-10", "--to", "2021-12", "--json"])
    if result.returncode != 0:
        if is_network_failure(result):
            return report("SKIP", "disconnections returns metadata", result.stderr[:240])
        return report("FAIL", "disconnections returns metadata", result.stderr[:240])
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return report("FAIL", "disconnections returns metadata", str(e))
    if data.get("status") == "metadata_only" and data.get("source", {}).get("page_url"):
        return report("PASS", "disconnections returns metadata")
    return report("FAIL", "disconnections returns metadata", result.stdout[:240])


results.append(test_disconnections_metadata())


def test_invalid_month_fails() -> str:
    result = run(["disconnections", "--from", "2021-13", "--to", "2021-12", "--json"])
    if result.returncode != 0 and "month must be" in result.stderr:
        return report("PASS", "invalid month exits non-zero")
    return report("FAIL", "invalid month exits non-zero", result.stderr[:240] or result.stdout[:240])


results.append(test_invalid_month_fails())

failures = results.count("FAIL")
skips = results.count("SKIP")
if failures:
    print(f"{failures} test(s) failed; {skips} skipped.")
    sys.exit(1)

print(f"All non-skipped tests passed; {skips} skipped.")
sys.exit(0)
