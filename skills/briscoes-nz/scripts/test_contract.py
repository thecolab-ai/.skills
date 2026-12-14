#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for briscoes-nz."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("briscoes_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_exits_nonzero(fn, label: str) -> None:
    try:
        fn()
    except SystemExit as exc:
        assert exc.code not in (0, None), f"{label}: expected non-zero exit, got {exc.code!r}"
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"{label}: expected SystemExit, got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected SystemExit, but call succeeded")


def fixture_checks() -> None:
    klevu_raw = json.loads((FIXTURES / "klevu-search.json").read_text(encoding="utf-8"))
    gql_raw = json.loads((FIXTURES / "graphql-product.json").read_text(encoding="utf-8"))
    fake_cfg = {"url": "https://aucs34.ksearchnet.com/cs/v2/search", "api_key": "fixture-key", "store_code": "briscoes"}

    # 1. Valid Klevu search fixture parses
    with patch.object(cli, "klevu_config", return_value=fake_cfg), patch.object(cli, "request_json", return_value=klevu_raw):
        res = cli.klevu_search("towel", limit=5)
    assert res["count"] == 2 and res["total_count"] == 42
    assert res["products"][0]["save_price"] == 20.0

    # 2. klevu_search must fail closed on non-dict or schema-drifted JSON
    for bad in ([], None, {}, {"queryResults": []}, {"queryResults": [{"id": "productList", "records": "bad"}]}):
        with patch.object(cli, "klevu_config", return_value=fake_cfg), patch.object(cli, "request_json", return_value=bad):
            assert_exits_nonzero(lambda: cli.klevu_search("towel"), f"klevu_search bad payload {bad!r}")

    # 3. to_number rejects bool and non-finite NaN/Inf
    assert cli.to_number(True) is None
    assert cli.to_number(float("nan")) is None
    assert cli.to_number(float("inf")) is None
    assert cli.to_number("1,234.50") == 1234.5

    # 4. print_stores and print_products must not crash with TypeError when store_id or sku is None
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.print_stores({"region": None, "count": 1, "elapsed_ms": 5, "stores": [{"store_id": None, "name": "Test Store"}]})
    assert "Test Store" in out.getvalue()

    out2 = io.StringIO()
    with contextlib.redirect_stdout(out2):
        cli.print_products({"query": "towel", "count": 1, "elapsed_ms": 5, "products": [{"sku": None, "name": "No SKU Towel", "price": 10.0}]})
    assert "No SKU Towel" in out2.getvalue()

    # 5. cmd_specials must not leave unfiltered Klevu total_count (42) as filtered specials total_count
    specials_out = io.StringIO()
    args = argparse.Namespace(query="towel", limit=5, page=1, json=True)
    with patch.object(cli, "klevu_config", return_value=fake_cfg), \
         patch.object(cli, "request_json", return_value=klevu_raw), \
         patch.object(cli, "graphql", return_value=gql_raw), \
         contextlib.redirect_stdout(specials_out):
        cli.cmd_specials(args)
    specials_payload = json.loads(specials_out.getvalue())
    assert specials_payload["count"] == 1
    assert specials_payload["total_count"] != 42, f"unfiltered total_count leaked: {specials_payload['total_count']!r}"


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
