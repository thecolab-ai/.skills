#!/usr/bin/env python3
"""Smoke tests for rental-bond-nz skill."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class Skip(str):
    """Why a live check could not run."""


def test(name: str, fn) -> bool | None:
    """True for a pass, False for a failure, None for a skip, which is never reported as a pass."""
    try:
        ok = fn()
        if isinstance(ok, Skip):
            print(f"[SKIP] {name}: {ok}")
            return None
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        return bool(ok)
    except Exception as exc:
        print(f"[FAIL] {name}")
        print(f"  error: {exc}")
        return False


def skip_reason(process: subprocess.CompletedProcess) -> str | None:
    """The CLI's own error when the source was unreachable, else None."""
    try:
        payload = json.loads(process.stdout)
    except json.JSONDecodeError:
        return None
    if process.returncode in {4, 5} and payload.get("error") in {"blocked", "upstream_unavailable"} and payload.get("message"):
        return f"{payload['error']}: {payload['message']}"
    return None


def is_json(process: subprocess.CompletedProcess) -> dict:
    text = process.stdout.strip()
    return json.loads(text) if text else {}


def test_help() -> bool:
    result = run(["--help"], timeout=20)
    return result.returncode == 0 and "market-rent" in result.stdout


def test_datasets() -> bool | Skip:
    result = run(["datasets", "--limit", "5", "--json"], timeout=120)
    if reason := skip_reason(result):
        return Skip(reason)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        return False
    data = is_json(result)
    if data.get("kind") != "tenancy_bond_datasets" or len(data["tenancy_asset_datasets"]) < 3:
        return False
    if data.get("complete") is True:
        return isinstance(data.get("ckan_count"), int)
    # Tenancy answered but data.govt.nz did not: an outage is a skip, a changed reply is a failure.
    problem = data.get("ckan_error") or {}
    if problem.get("error") in {"blocked", "upstream_unavailable"}:
        return Skip(f"data.govt.nz {problem['error']}: {problem.get('message')}")
    print(f"data.govt.nz: {problem.get('message') or 'incomplete answer without a reason'}")
    return False


def test_areas() -> bool | Skip:
    result = run(["areas", "--query", "Auckland", "--limit", "5", "--json"], timeout=120)
    if reason := skip_reason(result):
        return Skip(reason)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_market_rent_areas" and len(data["areas"]) == 5


def test_bonds() -> bool | Skip:
    result = run(["bonds", "--from", "2026-01", "--to", "2026-06", "--json"], timeout=120)
    if reason := skip_reason(result):
        return Skip(reason)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_bond_series" and len(data["records"]) == 6


def test_quarter_bonds() -> bool | Skip:
    result = run(["bonds", "--scope", "quarter", "--area", "Avondale", "--limit", "3", "--json"], timeout=120)
    if reason := skip_reason(result):
        return Skip(reason)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        return False
    data = json.loads(result.stdout)
    return data.get("scope") == "quarter" and data["returned"] == 3 and all(row["time_frame"] and "Avondale" in row["location"] for row in data["records"])


def test_market_rent() -> bool | Skip:
    result = run(["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--property-type", "house", "--bedrooms", "3", "--json"], timeout=120)
    if reason := skip_reason(result):
        return Skip(reason)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        return False
    data = is_json(result)
    return data.get("kind") == "tenancy_market_rent" and len(data["records"]) == 1 and data["records"][0]["median_rent"] > 0


def main() -> int:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rental_bond_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    rows, metadata, period_start = module.parse_market_rent_table(
        """
        <h5>Auckland - Avondale <span class="search_details">01 Oct 2025 - 31 Mar 2026</span></h5>
        <table><tr><td class="head_type"><h5>House</h5></td></tr>
        <tr><th>Size</th><th>Active bonds</th><th>Lower</th><th>Median</th><th>Upper</th></tr>
        <tr><td>3 bedrooms</td><td>120</td><td>$600</td><td>$680</td><td>$750</td></tr></table>
        """
    )
    if len(rows) != 1 or rows[0]["median_rent"] != 680 or metadata["area"] != "Auckland - Avondale" or period_start != "2025-10":
        print("[FAIL] fixture Tenancy market-rent table parser")
        return 1
    print("[PASS] fixture Tenancy market-rent table parser")

    tests = [
        ("--help includes market-rent", test_help),
        ("live datasets returns tenancy/CKAN data", test_datasets),
        ("live areas returns suggestion records", test_areas),
        ("live bonds returns monthly rows", test_bonds),
        ("live bonds returns quarterly rows", test_quarter_bonds),
        ("live market-rent returns a median", test_market_rent),
    ]
    results = [test(name, fn) for name, fn in tests]

    failed, skipped = results.count(False), results.count(None)
    if failed:
        print(f"{failed} smoke test(s) failed")
        return 1
    print(f"{skipped} live smoke test(s) skipped" if skipped else "All smoke tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
