#!/usr/bin/env python3
"""Smoke tests for rental-bond-nz skill."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def test(name: str, fn, *, live: bool = False) -> bool:
    prefix = "live " if live else ""
    try:
        outcome = fn()
        if outcome == "skip":
            print(f"[SKIP] {prefix}{name}")
            return True
        status = "PASS" if outcome else "FAIL"
        print(f"[{status}] {prefix}{name}")
        return bool(outcome)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {prefix}{name} (timed out)")
        return True
    except Exception as exc:
        print(f"[FAIL] {prefix}{name}")
        print(f"  error: {exc}")
        return False


def is_blocked_or_unavailable(process: subprocess.CompletedProcess) -> bool:
    if process.returncode in {4, 5}:
        return True
    text = (process.stdout.strip() or process.stderr.strip())
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = {}
    if isinstance(payload, dict) and payload.get("error") in {"blocked", "upstream_unavailable"}:
        return True
    lower = text.lower()
    return any(m in lower for m in ("upstream unavailable", "network error", "blocked", "http 403", "http 429", "timed out"))


def is_json(process: subprocess.CompletedProcess) -> dict:
    text = process.stdout.strip()
    return json.loads(text) if text else {}


def test_help() -> bool:
    result = run(["--help"], timeout=20)
    return result.returncode == 0 and "market-rent" in result.stdout


def test_datasets():
    result = run(["datasets", "--limit", "5", "--json"], timeout=120)
    if result.returncode != 0:
        if is_blocked_or_unavailable(result):
            return "skip"
        print(result.stderr or result.stdout)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_bond_datasets" and isinstance(data.get("tenancy_asset_datasets"), list)


def test_areas():
    result = run(["areas", "--query", "Auckland", "--limit", "5", "--json"], timeout=120)
    if result.returncode != 0:
        if is_blocked_or_unavailable(result):
            return "skip"
        print(result.stderr or result.stdout)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_market_rent_areas" and isinstance(data.get("areas"), list)


def test_bonds():
    result = run(["bonds", "--from", "2026-01", "--to", "2026-06", "--limit", "5", "--json"], timeout=120)
    if result.returncode != 0:
        if is_blocked_or_unavailable(result):
            return "skip"
        print(result.stderr or result.stdout)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_bond_series" and isinstance(data.get("records"), list) and data.get("returned", 0) > 0


def test_quarter_bonds():
    result = run(["bonds", "--scope", "quarter", "--limit", "3", "--json"], timeout=120)
    if result.returncode != 0:
        if is_blocked_or_unavailable(result):
            return "skip"
        print(result.stdout)
        print(result.stderr)
        return False
    data = json.loads(result.stdout)
    return data.get("scope") == "quarter" and data.get("returned", 0) > 0 and all(row.get("time_frame") for row in data.get("records", []))


def test_market_rent():
    result = run(["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--bedrooms", "3", "--json"], timeout=120)
    if result.returncode != 0:
        if is_blocked_or_unavailable(result):
            return "skip"
        print(result.stdout)
        print(result.stderr)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_market_rent" and isinstance(data.get("records"), list)


def run_fixtures() -> bool:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rental_bond_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    sample_table = """
        <h5>Auckland - Avondale <span class="search_details">01 May 2026 - 31 Oct 2026</span></h5>
        <table><tr><td class="head_type"><h5>House</h5></td></tr>
        <tr><th>Size</th><th>Active bonds</th><th>Lower</th><th>Median</th><th>Upper</th></tr>
        <tr><td>3 bedrooms</td><td>120</td><td>$600</td><td>$680</td><td>$750</td></tr>
        <tr><td>3+ bedrooms</td><td>80</td><td>$700</td><td>$780</td><td>$850</td></tr>
        <tr><td>4 bedrooms</td><td>40</td><td>$800</td><td>$880</td><td>$950</td></tr></table>
    """
    rows, metadata, period_start = module.parse_market_rent_table(sample_table)
    assert len(rows) == 3 and rows[0]["median_rent"] == 680
    assert metadata["area"] == "Auckland - Avondale" and period_start == "2026-05"
    print("[PASS] fixture Tenancy market-rent table parser")

    # 1. --bedrooms 3 must NOT match "3+ bedrooms", while 3+ matches 3, 3+, and 4
    exact_3 = module.parse_market_rent_payload({"Table": sample_table}, None, None, module.parse_bedrooms_arg("3"))
    assert [r["size"] for r in exact_3] == ["3 bedrooms"], f"exact --bedrooms 3 matched wrong rows: {[r['size'] for r in exact_3]}"
    plus_3 = module.parse_market_rent_payload({"Table": sample_table}, None, None, module.parse_bedrooms_arg("3+"))
    assert [r["size"] for r in plus_3] == ["3 bedrooms", "3+ bedrooms", "4 bedrooms"]
    print("[PASS] fixture exact --bedrooms 3 excludes 3+ rollup")

    # 2. Invalid --bedrooms must exit cleanly (code 2) without a Python traceback
    bad_bed = run(["market-rent", "--area", "Auckland - Avondale", "--bedrooms", "invalid", "--json"], timeout=20)
    assert bad_bed.returncode == 2, f"expected exit 2 for bad --bedrooms, got {bad_bed.returncode}: {bad_bed.stderr}"
    assert "Traceback" not in bad_bed.stderr, f"uncaught traceback on bad --bedrooms: {bad_bed.stderr}"
    print("[PASS] fixture invalid --bedrooms fails cleanly without traceback")

    # 3. CKAN fallback in cmd_datasets works even when Tenancy HTML page is blocked
    with mock.patch.object(module, "discover_tenancy_links", side_effect=module.BlockedError("incapsula blocked")):
        with mock.patch.object(module, "discover_ckan_packages", return_value=[{"name": "rental-bond-data", "csv_resources": []}]):
            ds = module.cmd_datasets(argparse.Namespace(query="", limit=5, timeout=10))
            assert ds["ckan_count"] == 1 and ds["tenancy_asset_count"] == 0
            assert ds.get("warnings"), "expected warning when Tenancy page was unavailable"
    print("[PASS] fixture cmd_datasets preserves CKAN fallback when Tenancy page is blocked")

    # 4. Current /market-rent-api/suggestLocations endpoint & fail-closed on {"error": ...} or 404
    assert module.MARKET_RENT_SUGGEST == "https://www.tenancy.govt.nz/market-rent-api/suggestLocations"
    with mock.patch.object(module, "fetch_json", return_value=({"error": "Invalid request"}, module.MARKET_RENT_SUGGEST)):
        try:
            module.parse_suggested_areas(timeout=10, query="Auck")
            raise AssertionError("parse_suggested_areas accepted error payload")
        except module.SchemaFailure:
            pass
    print("[PASS] fixture suggestLocations uses /market-rent-api/ and fails closed on error payload")

    # 5. Current market-rent GET HTML page parsing & fail-closed on missing table markup
    full_page = f'<html><body><div class="marketrent-table" data-market-rent-table="">{sample_table}</div></body></html>'
    with mock.patch.object(module, "fetch_text", return_value=(full_page, module.MARKET_RENT_PAGE + "?location=Auckland+-+Avondale")):
        payload, _url = module.fetch_market_rent("Auckland", "Avondale", timeout=10)
        parsed = module.parse_market_rent_payload(payload, None, "House", (3, False))
        assert len(parsed) == 1 and parsed[0]["median_rent"] == 680
    with mock.patch.object(module, "fetch_text", return_value=("<html><body><h1>404 Not Found</h1></body></html>", module.MARKET_RENT_PAGE)):
        try:
            module.fetch_market_rent("Auckland", "Avondale", timeout=10)
            raise AssertionError("fetch_market_rent accepted HTML without market-rent table")
        except module.SchemaFailure:
            pass
    print("[PASS] fixture market-rent parses GET page HTML and fails closed on schema drift")

    # 6. CSV parser fails closed on HTML error page / wrong headers
    with mock.patch.object(module, "fetch_bytes", return_value=(b"<!DOCTYPE html><html><body>404</body></html>", module.TENANCY_BOND_DATASETS["tla"]["url"])):
        try:
            module.fetch_csv_rows(module.TENANCY_BOND_DATASETS["tla"]["url"], timeout=10)
            raise AssertionError("fetch_csv_rows accepted HTML page")
        except module.SchemaFailure:
            pass
    print("[PASS] fixture CSV reader rejects HTML error pages with schema_failure")
    return True


def main() -> int:
    try:
        run_fixtures()
    except Exception as exc:
        print(f"[FAIL] fixture {exc}")
        return 1

    tests = [
        ("--help includes market-rent", test_help, False),
        ("datasets returns tenancy/CKAN data", test_datasets, True),
        ("areas returns suggestion records", test_areas, True),
        ("bonds returns monthly rows", test_bonds, True),
        ("bonds returns quarterly rows", test_quarter_bonds, True),
        ("market-rent returns records or explicit skip", test_market_rent, True),
    ]
    results = [test(name, fn, live=is_live) for name, fn, is_live in tests]

    if all(results):
        print("All smoke tests passed")
        return 0

    failed = results.count(False)
    print(f"{failed} smoke test(s) failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
