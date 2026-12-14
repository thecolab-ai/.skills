#!/usr/bin/env python3
"""Deterministic repository contract test for petdirect-nz."""
from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location(
        "petdirect_nz_contract_cli",
        SKILL_DIR / "scripts" / "cli.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run_regression_tests() -> None:
    mod = _load_cli()

    # 1. Single-variant @type: "Product" JSON-LD must be verified by apply_product_state
    single_ld = {
        "@type": "Product",
        "sku": "SINGLE-1",
        "name": "Single Pack Treats",
        "offers": {"price": "19.99", "priceCurrency": "NZD", "availability": "https://schema.org/InStock"},
    }
    state_ok = {
        "variants": [
            {"sku": "SINGLE-1", "discountedUnitPrice": 1599, "rrpPrice": 2199, "isMemberPrice": True}
        ]
    }
    product = mod.normalize_ld_product(single_ld, mod.BASE + "/p/single-pack/")
    assert product["variants"] == []
    mod.apply_product_state(product, state_ok)
    assert product["price"] == 15.99, product
    assert product["rrp"] == 21.99, product
    assert product["member_price"] is True, product

    # Single-variant Product with unverified SKU fails closed
    mismatch_state = {
        "variants": [
            {"sku": "OTHER-SKU", "discountedUnitPrice": 1599, "rrpPrice": 2199, "isMemberPrice": False}
        ]
    }
    product2 = mod.normalize_ld_product(single_ld, mod.BASE + "/p/single-pack/")
    try:
        mod.apply_product_state(product2, mismatch_state)
        raise AssertionError("unverified single-variant SKU was accepted")
    except mod.CliError:
        pass

    # Multi-variant ProductGroup neighbouring valid input still works
    group_ld = {
        "@type": "ProductGroup",
        "name": "Dry Dog Food",
        "hasVariant": [
            {
                "@type": "Product",
                "sku": "BAG-3KG",
                "name": "3kg",
                "offers": {"price": "45.00", "priceCurrency": "NZD", "availability": "https://schema.org/InStock"},
            }
        ],
    }
    group_state = {
        "variants": [
            {"sku": "BAG-3KG", "discountedUnitPrice": 3999, "rrpPrice": 4999, "isMemberPrice": True}
        ]
    }
    group_prod = mod.normalize_ld_product(group_ld, mod.BASE + "/p/dry-dog-food/")
    mod.apply_product_state(group_prod, group_state)
    assert group_prod["price"] == 39.99 and group_prod["rrp"] == 49.99 and group_prod["member_price"] is True

    # 2. "variants": null in normalize_hit does not raise TypeError
    hit = mod.normalize_hit(
        {
            "objectID": "1",
            "name": "Null Variant Hit",
            "bcCustomUrl": "/p/null-variant/",
            "cheapestVariant": {"discountedUnitPrice": 1299, "rrpPrice": 1499, "isInStock": True},
            "variants": None,
        }
    )
    assert hit["variants"] == [] and hit["price"] == 12.99

    # 3. "hits": null in search fails closed with CliError (not TypeError)
    null_hits_html = (
        '<script>window.__SERVER_STATE__ = {"initialResults":{"idx":{"results":'
        '[{"hits":null,"nbHits":1,"nbPages":1}]}}}; window.__LOCATION__ = "x";</script>'
    )
    with patch.object(mod, "fetch_text", return_value=(null_hits_html, mod.BASE + "/search?q=dog&page=1")):
        try:
            mod.search("dog", 5, 1, 10)
            raise AssertionError("null hits was accepted")
        except mod.CliError:
            pass

    # 4. fetch_text catches http.client.HTTPException and non-timeout OSError as CliError
    class BadOpener:
        def __init__(self, exc: Exception):
            self.exc = exc

        def open(self, request, timeout):
            raise self.exc

    for exc in (http.client.IncompleteRead(b"partial"), ConnectionResetError("reset by peer")):
        with patch.object(mod.urllib.request, "build_opener", return_value=BadOpener(exc)):
            try:
                mod.fetch_text(mod.BASE + "/p/test/")
                raise AssertionError(f"{type(exc).__name__} was not converted to CliError")
            except mod.CliError:
                pass

    # 5. emit enforces allow_nan=False
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mod.emit({"command": "search", "bad": float("nan")}, True)
        raise AssertionError("NaN was accepted by emit")
    except ValueError:
        pass

    # 6. SKILL.md documents search --page
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "--page" in skill_md, "SKILL.md must document search --page"

    print("[PASS] petdirect-nz contract regression tests (6 checks)")


if __name__ == "__main__":
    run_regression_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
