#!/usr/bin/env python3
"""Deterministic repository contract test for property-rates-nz."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location(
        "property_rates_contract_cli",
        SKILL_DIR / "scripts" / "cli.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_cli(mod, argv: list[str]):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = mod.main(argv)
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return code, out.getvalue(), err.getvalue()


def run_regression_tests() -> None:
    mod = _load_cli()

    # 1. parse_int rejects bool, Infinity, -Infinity, NaN, and handles valid values
    assert mod.parse_int("1,234.5") == 1235
    assert mod.parse_int(0) == 0
    assert mod.parse_int(True) is None
    assert mod.parse_int(False) is None
    assert mod.parse_int("Infinity") is None
    assert mod.parse_int("-Infinity") is None
    assert mod.parse_int("NaN") is None
    assert mod.parse_int(float("inf")) is None
    assert mod.parse_int(float("nan")) is None

    # 2. fmt_dollar preserves exact annual rates under $1M while keeping $X.XXM at >= $1M
    assert mod.fmt_dollar(3450) == "$3,450", mod.fmt_dollar(3450)
    assert mod.fmt_dollar(850_000) == "$850,000", mod.fmt_dollar(850_000)
    assert mod.fmt_dollar(1_500_000) == "$1.50M", mod.fmt_dollar(1_500_000)
    assert mod.fmt_dollar(500) == "$500"
    assert mod.fmt_dollar(None) == "N/A"

    # 3. cmd_rates fails closed on empty {} response in both --json and plain modes
    with patch.object(mod, "fetch_rates", return_value={}):
        code, out, err = _run_cli(mod, ["rates", "12344153300", "--json"])
        assert code != 0, (code, out, err)
        assert out == "", out
        assert "no valuation data" in json.loads(err)["error"].lower()

        code, out, err = _run_cli(mod, ["rates", "12344153300"])
        assert code != 0, (code, out, err)
        assert "no valuation data" in err.lower()

    # 4. cmd_rates succeeds on valid assessment payload (neighbouring valid input)
    valid_raw = {
        "capitalValue": "1500000",
        "landValue": "1000000",
        "valueOfImprovements": "500000",
        "totalRates": "3450.20",
        "valuationNumber": "12345-67890",
        "rateAccountKey": "12344153300",
        "area": "600",
        "localBoard": "Waitematā",
    }
    with patch.object(mod, "fetch_rates", return_value=valid_raw):
        code, out, err = _run_cli(mod, ["rates", "12344153300", "--json"])
        assert code == 0 and err == ""
        data = json.loads(out)
        assert data["property"]["capital_value"] == 1_500_000
        assert data["property"]["annual_rates"] == 3450

        code, out, err = _run_cli(mod, ["rates", "12344153300"])
        assert code == 0 and "$1.50M" in out and "$3,450" in out, out

    # 5. fetch_text passes allowed_hosts and expect_json
    captured: dict = {}

    def fake_fetch_text(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return '{"capitalValue": 1000000}'

    with patch.object(mod.nzfetch, "fetch_text", side_effect=fake_fetch_text):
        mod.fetch_text(mod.PROPERTY_API + "/123/rate-assessment", expect_json=True)
    assert captured.get("allowed_hosts") == {
        "www.aucklandcouncil.govt.nz",
        "experience.aucklandcouncil.govt.nz",
    }, captured
    assert captured.get("expect_json") is True, captured

    # 6. allow_nan=False enforced in cli.py
    cli_source = (SKILL_DIR / "scripts" / "cli.py").read_text(encoding="utf-8")
    assert "allow_nan=False" in cli_source

    print("[PASS] property-rates-nz contract regression tests (6 checks)")


if __name__ == "__main__":
    run_regression_tests()
    tests = unittest.TestLoader().discover(str(SKILL_DIR / "tests"))
    if not unittest.TextTestRunner(stream=sys.stderr).run(tests).wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
