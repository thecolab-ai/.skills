#!/usr/bin/env python3
"""Deterministic repository contract test for petrolmate-nz-au."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location(
        "petrolmate_contract_cli",
        SKILL_DIR / "scripts" / "cli.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_cli(mod, argv: list[str]):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = mod.main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return code, out.getvalue(), err.getvalue()


def run_regression_tests() -> None:
    mod = _load_cli()

    # 1. _safe_float handles bad strings, None, bool, NaN, Inf, and valid floats
    assert mod._safe_float("249.9", 0.0) == 249.9
    assert mod._safe_float("N/A", 99999.0) == 99999.0
    assert mod._safe_float("", 99999.0) == 99999.0
    assert mod._safe_float(True, 99999.0) == 99999.0
    assert mod._safe_float("nan", 99999.0) == 99999.0
    assert mod._safe_float("inf", 99999.0) == 99999.0
    assert mod._safe_float(["bad"], 99999.0) == 99999.0

    # 2. JSON count matches sliced stations[:limit], and plain output handles None source
    sample_stations = [
        {
            "name": "Z St Heliers",
            "brand": "Z",
            "address": "1 Main Rd",
            "latitude": -36.8501,
            "longitude": 174.8501,
            "price": "249.9",
            "fuel_code": "ULP",
            "fuel_name": "Unleaded Petrol",
            "hours_old": "2",
            "source": "Gaspy",
        },
        {
            "name": "BP Mission Bay",
            "brand": "BP",
            "address": "2 Tamaki Dr",
            "latitude": -36.8510,
            "longitude": 174.8490,
            "price": "N/A",
            "fuel_code": "ULP",
            "fuel_name": "Unleaded Petrol",
            "hours_old": "3",
            "source": None,
        },
        {
            "name": "Mobil Kohi",
            "brand": "Mobil",
            "address": "3 Kohi Rd",
            "latitude": -36.8520,
            "longitude": 174.8480,
            "price": "255.9",
            "fuel_code": "ULP",
            "fuel_name": "Unleaded Petrol",
            "hours_old": "4",
            "source": "Gaspy",
        },
    ]
    with patch.object(mod, "request_json", return_value={"success": True, "stations": [dict(s) for s in sample_stations]}):
        code, out, _ = _run_cli(mod, ["search", "--location", "st heliers", "--limit", "2", "--json"])
        assert code == 0
        payload = json.loads(out)
        assert len(payload["stations"]) == 2
        assert payload["count"] == 2, payload

    with patch.object(mod, "request_json", return_value={"success": True, "stations": [dict(s) for s in sample_stations]}):
        code, out, _ = _run_cli(mod, ["search", "--location", "st heliers", "--limit", "2"])
        assert code == 0
        assert "$2.499" in out and "Source: Gaspy" in out, out

    # 3. Malformed / non-dict / null JSON responses fail closed across all API helpers
    for bad in (None, [], {"success": True, "stations": None}, {"success": True, "stations": ["bad"]}):
        with patch.object(mod, "request_json", return_value=bad):
            code, _, err = _run_cli(mod, ["search", "--location", "st heliers", "--json"])
            assert code == 1 and "petrolmate:" in err, (bad, code, err)

    for bad_geo in (None, [], {"success": True, "results": None}, {"success": True, "results": ["bad"]}, {"success": True, "results": [{"lat": "bad", "lon": 174.0}]}):
        with patch.object(mod, "request_json", return_value=bad_geo):
            code, _, err = _run_cli(mod, ["search", "--location", "Unknown Town NZ", "--json"])
            assert code == 1 and "petrolmate:" in err, (bad_geo, code, err)

    for bad_ip in (None, [], {"success": True, "latitude": "bad", "longitude": 174.0}):
        with patch.object(mod, "request_json", return_value=bad_ip):
            code, _, err = _run_cli(mod, ["search", "--geoip", "--json"])
            assert code == 1 and "petrolmate:" in err, (bad_ip, code, err)

    # 4. --limit <= 0 and --radius <= 0 / NaN rejected
    for bad_args in (
        ["search", "--location", "auckland", "--limit", "0"],
        ["search", "--location", "auckland", "--limit", "-5"],
        ["search", "--location", "auckland", "--radius", "0"],
        ["search", "--location", "auckland", "--radius", "-2"],
        ["search", "--location", "auckland", "--radius", "nan"],
        ["search", "--lat", "nan", "--lon", "174.76"],
    ):
        code, _, _ = _run_cli(mod, bad_args)
        assert code == 2, (bad_args, code)

    # 5. request_json enforces allowed_hosts={"petrolmate.com.au"} and expect_json=True
    captured: dict = {}

    def fake_fetch_bytes(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return b'{"success": true}', "application/json", url

    with patch.object(mod.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        assert mod.request_json("/api/geoip", {}) == {"success": True}
    assert captured.get("allowed_hosts") == {"petrolmate.com.au"}, captured
    assert captured.get("expect_json") is True, captured

    # 6. emit_json enforces allow_nan=False
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mod.emit_json({"bad": float("nan")})
        raise AssertionError("NaN was accepted by emit_json")
    except ValueError:
        pass

    # 7. Antipodal haversine_km does not crash
    assert mod.haversine_km(0.0, 0.0, 0.0, 180.0) > 20000.0

    print("[PASS] petrolmate-nz-au contract regression tests (7 checks)")


if __name__ == "__main__":
    run_regression_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
