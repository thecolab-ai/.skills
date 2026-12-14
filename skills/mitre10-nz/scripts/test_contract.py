#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("mitre10_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_national_promo_zero_not_sale() -> None:
    cli = _load_cli()
    no_promo = cli.parse_algolia_product(
        {
            "objectID": "SKU-0",
            "name": "Standard Hammer",
            "brandName": "Test",
            "prices": {"nationalRRP": 49.0, "nationalPromo": 0},
        }
    )
    assert no_promo["price"]["value"] == 49.0, f"got {no_promo['price']}"
    assert no_promo["price"]["promo"] is None, f"promo=0 leaked: {no_promo['price']}"
    assert cli.has_sale_price(no_promo) is False
    assert cli.product_price_label(no_promo) == "$49.00"

    real_promo = cli.parse_algolia_product(
        {
            "objectID": "SKU-1",
            "name": "Sale Hammer",
            "brandName": "Test",
            "prices": {"nationalRRP": 49.0, "nationalPromo": 35.0},
        }
    )
    assert real_promo["price"]["value"] == 35.0
    assert real_promo["price"]["promo"] == 35.0
    assert cli.has_sale_price(real_promo) is True
    assert "promo" in cli.product_price_label(real_promo)


def test_stores_paging_and_post_slice_count() -> None:
    cli = _load_cli()
    fake_stores = [{"staticStoreCode": str(i), "displayName": f"Store {i}"} for i in range(5)]
    fake_payload = {"stores": fake_stores, "pagination": {"totalResults": 5}}

    buf = io.StringIO()
    with mock.patch.object(cli, "request_json", return_value=fake_payload), contextlib.redirect_stdout(buf):
        cli.cmd_stores(SimpleNamespace(region=None, limit=2, page=1, json=True))
    out = json.loads(buf.getvalue())
    assert [s["code"] for s in out["stores"]] == ["2", "3"], f"page=1 ignored: {out['stores']}"
    assert out["count"] == 2, f"pre-slice count leaked: {out['count']}"


def test_algolia_limit_clamping() -> None:
    cli = _load_cli()
    hits = [
        {"objectID": f"SKU-{i}", "name": f"Item {i}", "prices": {"nationalRRP": 10.0 + i, "nationalPromo": 0}}
        for i in range(4)
    ]
    fake_resp = {"results": [{"hits": hits, "nbHits": 4, "page": 0, "nbPages": 1}]}
    with mock.patch.object(cli, "request_json", return_value=fake_resp):
        res_neg = cli.algolia_search("drill", limit=-1)
        assert res_neg["count"] == 1 and len(res_neg["products"]) == 1, f"unclamped negative limit: {res_neg}"
        res_zero = cli.algolia_search("drill", limit=0)
        assert res_zero["count"] == 1 and len(res_zero["products"]) == 1, f"unclamped zero limit: {res_zero}"


def test_cmd_product_fails_closed_on_empty_occ() -> None:
    cli = _load_cli()
    for bad in ({}, None, [], {"errors": [{"message": "not found"}]}):
        with mock.patch.object(cli, "request_json", return_value=bad):
            try:
                cli.cmd_product(SimpleNamespace(code="9999999", json=True))
            except SystemExit as exc:
                assert exc.code != 0, f"expected non-zero exit for {bad!r}"
            else:
                raise AssertionError(f"cmd_product failed open for {bad!r}")


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_national_promo_zero_not_sale()
    test_stores_paging_and_post_slice_count()
    test_algolia_limit_clamping()
    test_cmd_product_fails_closed_on_empty_occ()
    print("[PASS] contract mitre10-nz promo, paging, limit clamp, and product fail-closed")
    raise SystemExit(0)
