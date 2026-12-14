#!/usr/bin/env python3
"""Deterministic repository and parser contract test for pbtech-nz."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    # Search and product parsing are main's code; these rows pin main's behaviour.
    # 1. A designated result list inside an aside is still a result (recheck10).
    aside_html = """<main><aside aria-label="Search results"><article>
  <a title="USB-C Cable 1m" href="/product/CABL100"
     data-product-code="CABL100">USB-C Cable 1m</a>
  <div class="ginc"><span class="full-price">$14.99</span></div>
</article></aside></main>"""
    rows = cli.parse_cards(aside_html, limit=10)
    require([(r["code"], r["price_nzd"]) for r in rows] == [("CABL100", 14.99)], f"aside result list lost: {rows}")

    # 2. Product detail reports the main product's price, not an accessory's (recheck10).
    detail_html = """<aside>
  <h2>Optional adapter</h2>
  <span class="ginc"><span>$</span><span>9</span><span>.99</span></span>
</aside>
<main>
  <h1 class="np_title">USB-C Cable 1m</h1>
  <span class='ginc'><span>$</span><span>39</span><span>.99</span></span>
</main>"""
    prod = cli.parse_product(detail_html, "https://www.pbtech.co.nz/product/CABL100")
    require(prod["price_nzd"] == 39.99, f"detail price should be the main product's: {prod}")

    test_card_price_regression_table()

    # 3. parse_stores (main's layout) never emits non-finite or malformed coordinates.
    stores_html = (
        '<div class="col-12 col-xl-3 col-lg-4 col-sm-6 mb-4 stores " data-coord="[-36.85, 174.76]">'
        '<h3 class="store-name">Auckland Central</h3><h4 class="card-subtitle">123 Queen St, Auckland</h4>'
        '<a href="stores/auckland">Details</a></div>'
        '<div class="col-12 col-xl-3 col-lg-4 col-sm-6 mb-4 stores " data-coord="[bad, coord]">'
        '<h3 class="store-name">Wellington</h3><h4 class="card-subtitle">456 Lambton Quay, Wellington</h4>'
        '<a href="stores/wellington">Details</a></div>'
        '<div class="col-12 col-xl-3 col-lg-4 col-sm-6 mb-4 stores " data-coord="[NaN, Infinity]">'
        '<h3 class="store-name">Christchurch</h3><h4 class="card-subtitle">1 Example Road</h4></div>'
        '</div></div><footer></footer>'
    )
    stores = cli.parse_stores(stores_html, limit=10)
    require([s["name"] for s in stores] == ["Auckland Central", "Wellington", "Christchurch"], f"stores wrong: {stores}")
    require(stores[0]["latitude"] == -36.85 and stores[0]["longitude"] == 174.76, f"store 0 wrong: {stores[0]}")
    require(all(s["latitude"] is None and s["longitude"] is None for s in stores[1:]), f"bad coords not null: {stores[1:]}")


def test_card_price_regression_table() -> None:
    import unittest
    import test_regressions

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_regressions.CardPriceRegressionTable)
    outcome = unittest.TestResult()
    suite.run(outcome)
    failures = [str(test) + ": " + trace.strip().splitlines()[-1] for test, trace in outcome.failures + outcome.errors]
    require(not failures, f"card price regression table failed: {failures}")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
