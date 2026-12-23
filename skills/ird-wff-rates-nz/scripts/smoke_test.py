#!/usr/bin/env python3
"""Smoke tests for ird-wff-rates-nz."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cli.py"


def _load_cli():
    spec = importlib.util.spec_from_file_location("ird_wff_rates_smoke_cli", CLI)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(CLI), *args], text=True, capture_output=True, timeout=30)


def assert_json(cp: subprocess.CompletedProcess[str]) -> dict:
    assert cp.returncode == 0, cp.stderr or cp.stdout
    return json.loads(cp.stdout)


def test_help() -> None:
    cp = run("--help")
    assert cp.returncode == 0
    assert "FamilyBoost" in cp.stdout or "WFF" in cp.stdout


def test_rates_json() -> None:
    data = assert_json(run("rates", "--year", "2027", "--json"))
    assert data["ok"] is True
    assert data["data"]["tax_year"] == 2027
    assert data["data"]["thresholds"]["wff_family_income_abatement_threshold"]["amount"] == 44900
    ftc = data["data"]["credits"]["family-tax-credit"]
    assert ftc["amounts"][0]["annual"] == 7921
    assert ftc["amounts"][1]["weekly"] == 124
    assert any("ird.govt.nz" in s for s in data["sources"])


def test_historical_rates() -> None:
    expected = json.loads((ROOT / "tests/fixtures/ird-2026.json").read_text())
    payload = assert_json(run("rates", "--year", "2026", "--json"))
    data = payload["data"]
    assert data["period"] == f"{expected['from']} to {expected['to']}"
    limits = data["thresholds"]
    threshold = limits["wff_family_income_abatement_threshold"]["amount"]
    assert threshold == expected["threshold"], f"2026 threshold {threshold}, expected 42700"
    assert limits["wff_abatement_rate"]["rate"] == expected["abatement"]
    credits = data["credits"]
    for unit in ("annual", "weekly"):
        assert [row[unit] for row in credits["family-tax-credit"]["amounts"]] == expected[f"family_credit_{unit}"]
        assert credits["mftc"]["amounts"][0][unit] == expected[f"minimum_after_tax_{unit}"]
    for args in (("thresholds",), ("credit", "get", "mftc")):
        result = assert_json(run(*args, "--year", "2026", "--json"))
        assert result["data"]["thresholds"] == limits
        assert result["meta"]["source_url"].endswith("ir271-2026.pdf")
        assert result["meta"]["retrieved_at"].endswith("Z")


def test_credit_alias_json() -> None:
    data = assert_json(run("credit", "get", "best-start", "--year", "2027", "--json"))
    assert data["data"]["slug"] == "best-start"
    assert data["data"]["amounts"][0]["weekly"] == 77
    assert data["data"]["thresholds"]["best_start_abatement_rate"]["rate"] == 0.21


def test_familyboost_json() -> None:
    data = assert_json(run("familyboost", "--json"))
    current = data["data"]["periods"][-1]
    assert current["reimbursement_rate"] == 0.40
    assert current["maximum_payment_quarterly"] == 1560
    assert current["household_income_cap_quarterly"] == 57286
    assert "licensed early childhood education" in " ".join(data["data"]["eligibility_summary"])


def test_unknown_year_clean_error() -> None:
    cp = run("thresholds", "--year", "1999", "--json")
    assert cp.returncode == 2
    err = json.loads(cp.stderr)
    assert err["ok"] is False
    assert err["error"] == "not_found"


def test_probe_parser_fixture() -> None:
    cli = _load_cli()
    sample = "<html><body><p>Last updated: 15 January 2026</p><a href='#'>Jump back</a></body></html>"
    with mock.patch.object(cli, "fetch_text", return_value=sample):
        probe = cli.page_probe(cli.SOURCES["best-start"], 5)
    assert probe["available"] is True
    assert probe["last_updated"] == "15 January 2026"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.print_human({"ok": True, "disclaimer": cli.DISCLAIMER, "data": cli.FAMILYBOOST, "source_checks": [probe]})
    assert "Source checks:" in buf.getvalue()
    assert "15 January 2026" in buf.getvalue()


def test_live_probe() -> str:
    data = assert_json(run("--timeout", "10", "credit", "get", "best-start", "--year", "2027", "--probe", "--json"))
    checks = data.get("source_checks")
    assert isinstance(checks, list) and len(checks) == 1
    check = checks[0]
    if not check.get("available"):
        detail = check.get("detail") or check.get("error") or "upstream_unavailable"
        return f"skip: upstream unavailable ({detail})"
    assert check.get("text_sample"), "expected non-empty text_sample on available IRD page"
    return "live"


def main() -> int:
    tests = [
        ("contract", test_help),
        ("fixture", test_rates_json),
        ("fixture", test_historical_rates),
        ("contract", test_credit_alias_json),
        ("contract", test_familyboost_json),
        ("contract", test_unknown_year_clean_error),
        ("fixture", test_probe_parser_fixture),
    ]
    for kind, test in tests:
        try:
            test()
            print(f"[PASS] {kind} {test.__name__}")
        except Exception as exc:
            print(f"not ok - {test.__name__}: {exc}", file=sys.stderr)
            return 1
    try:
        result = test_live_probe()
        if result.startswith("skip:"):
            print(f"[SKIP] live test_live_probe ({result[5:].strip()})")
        else:
            print("[PASS] live test_live_probe")
    except Exception as exc:
        print(f"not ok - test_live_probe: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
