#!/usr/bin/env python3
"""Deterministic repository contract test for paknsave-nz."""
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
        "paknsave_nz_contract_cli",
        SKILL_DIR / "scripts" / "cli.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_cmd(module, argv: list[str], *, include_account: bool = False):
    parser = module.build_parser(include_account=include_account)
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            args = parser.parse_args(argv)
            args.func(args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return code, out.getvalue(), err.getvalue()


def run_regression_tests() -> None:
    mod = _load_cli()

    # 1. Account/cart commands remain gated without credentials
    assert not mod.account_commands_enabled({})
    guest_help = mod.build_parser(include_account=False).format_help()
    for hidden in ("auth", "orders", "list-create", "list-update", "cart", "cart-update"):
        assert hidden not in guest_help

    # 2. cmd_stores: accepts dict{"stores": [...]} and bare list[dict], fails closed on None/non-list
    store_item = {
        "id": "store-1",
        "name": "PAK'nSAVE Papakura",
        "address": "331 Great South Rd",
        "clickAndCollect": True,
        "delivery": False,
    }
    with patch.object(mod, "api", return_value={"stores": [store_item]}):
        code, out, _ = _run_cmd(mod, ["stores", "--query", "papakura", "--json"])
        assert code == 0 and json.loads(out)[0]["id"] == "store-1"
    with patch.object(mod, "api", return_value=[store_item]):
        code, out, _ = _run_cmd(mod, ["stores", "--json"])
        assert code == 0 and json.loads(out)[0]["id"] == "store-1"
    for bad in (None, {"error": "bad"}, {"stores": None}, ["not-a-dict"]):
        with patch.object(mod, "api", return_value=bad):
            code, _, err = _run_cmd(mod, ["stores", "--json"])
            assert code == 1 and "paknsave:" in err, (bad, code, err)

    # 3. cmd_categories: URL-encodes store_id and fails closed on non-list/malformed nodes
    seen_paths: list[str] = []

    def fake_cat_api(method: str, path: str, data=None):
        seen_paths.append(path)
        return [{"name": "Pantry", "children": [{"name": "Pasta", "children": []}]}]

    with patch.object(mod, "api", side_effect=fake_cat_api):
        code, out, _ = _run_cmd(mod, ["categories", "--store-id", "store/a b"])
        assert code == 0 and "- Pantry" in out and "  - Pasta" in out
        assert seen_paths[-1] == "/store/store%2Fa%20b/categories", seen_paths[-1]
    for bad in (None, {"error": "bad"}, ["not-a-dict"]):
        with patch.object(mod, "api", return_value=bad):
            code, _, err = _run_cmd(mod, ["categories"])
            assert code == 1 and "paknsave:" in err, (bad, code, err)

    # 4. cmd_search: valid dict{"products": [...]} passes, None/list/missing-products fails closed
    valid_product = {
        "productId": "5201479-EA-000",
        "brand": "Anchor",
        "name": "Blue Milk 2L",
        "singlePrice": {"price": 429},
    }
    with patch.object(mod, "api", return_value={"products": [valid_product]}):
        code, out, _ = _run_cmd(mod, ["search", "milk"])
        assert code == 0 and "$4.29" in out
    for bad in (None, [], {"error": "bad"}, {"products": None}, {"products": ["bad"]}):
        with patch.object(mod, "api", return_value=bad):
            code, _, err = _run_cmd(mod, ["search", "milk", "--json"])
            assert code == 1 and "paknsave:" in err, (bad, code, err)

    # 5. cmd_product: URL-encodes store_id and fails closed on non-dict/missing-products
    seen_paths.clear()

    def fake_prod_api(method: str, path: str, data=None):
        seen_paths.append(path)
        return {"products": [valid_product]}

    with patch.object(mod, "api", side_effect=fake_prod_api):
        code, out, _ = _run_cmd(mod, ["product", "5201479", "--store-id", "store/a b"])
        assert code == 0 and "Anchor" in out
        assert seen_paths[-1] == "/store/store%2Fa%20b/decorateProducts", seen_paths[-1]
    for bad in (None, [], {"error": "bad"}, {"products": None}):
        with patch.object(mod, "api", return_value=bad):
            code, _, err = _run_cmd(mod, ["product", "5201479", "--json"])
            assert code == 1 and "paknsave:" in err, (bad, code, err)

    # 6. exchange_for_paknsave_tokens catches AuthHTTPError cleanly instead of traceback
    with patch.object(
        mod,
        "auth_http",
        side_effect=mod.AuthHTTPError(503, "UNAVAILABLE", "service down"),
    ), contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            mod.exchange_for_paknsave_tokens("acc", "ref", "dev-1")
            raise AssertionError("expected SystemExit")
        except SystemExit as exc:
            assert exc.code == 2, exc.code
            assert "paknsave:" in err.getvalue()

    # 7. list-update / cart-update require --quantity; list-add / cart-add default to 1
    acc_parser = mod.build_parser(include_account=True)
    assert acc_parser.parse_args(["list-add", "L1", "5201479"]).quantity == 1
    assert acc_parser.parse_args(["cart-add", "5201479"]).quantity == 1
    for missing_qty in (
        ["list-update", "L1", "5201479"],
        ["cart-update", "5201479"],
    ):
        code, _, err = _run_cmd(mod, missing_qty, include_account=True)
        assert code == 2 and "--quantity" in err, (missing_qty, code, err)

    # 8. print_json enforces allow_nan=False
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mod.print_json({"bad": float("nan")})
        raise AssertionError("NaN was accepted by print_json")
    except ValueError:
        pass

    print("[PASS] paknsave-nz contract regression tests (8 checks)")


if __name__ == "__main__":
    run_regression_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
