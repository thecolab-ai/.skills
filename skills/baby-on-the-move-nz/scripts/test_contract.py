#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for baby-on-the-move-nz."""
from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("botm_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    suggest_raw = json.loads((FIXTURES / "suggest.json").read_text(encoding="utf-8"))
    product_raw = json.loads((FIXTURES / "product.json").read_text(encoding="utf-8"))

    # 1. Search fixture + emit() when price_max is None must not crash with TypeError
    orig_fetch_json = cli.fetch_json
    cli.fetch_json = lambda url, timeout: (suggest_raw, url)
    try:
        search_res = cli.search_products("cot", 5, 10)
    finally:
        cli.fetch_json = orig_fetch_json
    assert search_res["count"] == 1
    assert search_res["products"][0]["price_min"] == 199.0
    assert search_res["products"][0]["price_max"] is None

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.emit(search_res, json_output=False)
    assert "NZ$199.00" in out.getvalue() and "Fixture Travel Cot" in out.getvalue()

    # Valid range (price_min != price_max) continues to format as a range
    range_payload = {
        **search_res,
        "products": [{**search_res["products"][0], "price_min": 149.0, "price_max": 199.0}],
    }
    out2 = io.StringIO()
    with contextlib.redirect_stdout(out2):
        cli.emit(range_payload, json_output=False)
    assert "NZ$149.00\u2013199.00" in out2.getvalue()

    # 2. Product detail fixture
    cli.fetch_json = lambda url, timeout: (product_raw, url)
    try:
        detail_res = cli.product_detail("fixture-travel-cot", 10)
    finally:
        cli.fetch_json = orig_fetch_json
    assert detail_res["product"]["price"] == 199.0
    assert detail_res["product"]["variants"][0]["sku"] == "COT-CH-1"

    # 3. Stream / socket errors must map to StorefrontError
    orig_build = cli.urllib.request.build_opener
    for exc_obj in (http.client.IncompleteRead(b"partial"), ConnectionResetError("reset")):
        class _ErrOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        cli.urllib.request.build_opener = lambda *h, o=_ErrOpener(): o
        try:
            cli.fetch(cli.BASE_URL + "/test", 10, "application/json")
        except cli.StorefrontError:
            pass
        else:
            raise AssertionError(f"{type(exc_obj).__name__} was not converted to StorefrontError")
        finally:
            cli.urllib.request.build_opener = orig_build


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
