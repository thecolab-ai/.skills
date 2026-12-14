#!/usr/bin/env python3
"""Deterministic repository contract test and Odoo HTML fixture checks for babycity-nz."""
from __future__ import annotations

import http.client
import importlib.util
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("babycity_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    # 1. Product detail: unrelated `disabled` nav button elsewhere in HTML must NOT mark product out of stock
    detail_html = (FIXTURES / "product-detail.html").read_text(encoding="utf-8")
    parsed_detail = cli.parse_product_page(detail_html, "fixture-travel-cot-456")
    assert parsed_detail["available"] is True, f"false out-of-stock due to unrelated disabled button: {parsed_detail}"
    assert parsed_detail["price"] == 299.0

    # A disabled Add-to-Cart button itself MUST mark product unavailable
    disabled_btn_html = detail_html.replace(
        '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft" aria-disabled="false">Add to Cart</button>',
        '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft disabled" disabled>Add to Cart</button>',
    )
    assert cli.parse_product_page(disabled_btn_html, "fixture-travel-cot-456")["available"] is False

    # 2. Search results: do not hardcode available=True; detect Out of Stock badge -> False, unknown -> None
    search_html = (FIXTURES / "search-results.html").read_text(encoding="utf-8")
    items = [cli.normalize_search(item) for item in cli.parse_search_page(search_html, 5)]
    assert len(items) == 2
    assert items[0]["handle"] == "fixture-travel-cot-456" and items[0]["available_online"] is None
    assert items[1]["handle"] == "fixture-sold-out-stroller-457" and items[1]["available_online"] is False
    assert items[1]["price_min"] == 1199.5

    # 3. Legitimate Odoo zero-result search must return [] (not fail as schema error)
    empty_html = (FIXTURES / "search-empty.html").read_text(encoding="utf-8")
    assert cli.parse_search_page(empty_html, 5) == []

    # Unrecognised / drifted HTML with no product cards and no Odoo empty-search marker still fails closed
    try:
        cli.parse_search_page("<html><body><h1>Unexpected error page</h1></body></html>", 5)
    except cli.StorefrontError:
        pass
    else:
        raise AssertionError("drifted HTML was accepted as zero results")

    # 4. Stream / socket errors must map to StorefrontError
    orig_build = cli.urllib.request.build_opener
    for exc_obj in (http.client.IncompleteRead(b"partial"), ConnectionResetError("reset")):
        class _ErrOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        cli.urllib.request.build_opener = lambda *h, o=_ErrOpener(): o
        try:
            cli.fetch(cli.BASE_URL + "/shop", 10, "text/html")
        except cli.StorefrontError:
            pass
        else:
            raise AssertionError(f"{type(exc_obj).__name__} was not converted to StorefrontError")
        finally:
            cli.urllib.request.build_opener = orig_build


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
