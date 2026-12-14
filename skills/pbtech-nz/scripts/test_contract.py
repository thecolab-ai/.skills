#!/usr/bin/env python3
"""Deterministic repository and parser contract test for pbtech-nz."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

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
    # 1. Image anchor before title anchor with same data-product-code must NOT drop the product.
    #    Price selection is main's window around the link, so card prices are not isolated here.
    cards_html = """
    <div class="item">
      <a data-product-code="SSD001" href="/product/SSD001"><img class="product-image-thumb" src="https://www.pbtech.co.nz/img/1.jpg"></a>
      <a data-product-code="SSD001" href="/product/SSD001">Crucial 1TB NVMe SSD</a>
    </div>
    <div class="item">
      <a data-product-code="SSD002" href="/product/SSD002">Samsung 2TB NVMe SSD</a>
      <div class="ginc"><span class="full-price">$299.00</span></div>
    </div>
    """
    rows = cli.parse_cards(cards_html, limit=10)
    require(len(rows) == 2, f"expected 2 cards (image anchor dropped product?): {rows}")
    require(rows[0]["code"] == "SSD001" and rows[0]["title"] == "Crucial 1TB NVMe SSD", f"card 1 wrong: {rows[0]}")
    require(rows[0]["image"] == "https://www.pbtech.co.nz/img/1.jpg", f"card 1 lost image anchor thumb: {rows[0]}")
    require(rows[1]["code"] == "SSD002" and rows[1]["price_nzd"] == 299.0, f"card 2 wrong: {rows[1]}")

    # 1b. Three cards with an image anchor first: all are returned and card 1 keeps its own price.
    two_priced_html = """
    <div class="item">
      <a data-product-code="SSD101" href="/product/SSD101"><img class="product-image-thumb" src="https://www.pbtech.co.nz/img/101.jpg"></a>
      <a data-product-code="SSD101" href="/product/SSD101">Crucial 1TB NVMe SSD</a>
      <div class="ginc"><span class="full-price">$149.00</span></div>
    </div>
    <div class="item">
      <a data-product-code="SSD102" href="/product/SSD102">Samsung 2TB NVMe SSD</a>
      <div class="ginc"><span class="full-price">$299.00</span></div>
    </div>
    <div class="item">
      <a data-product-code="SSD103" href="/product/SSD103">WD Black 4TB NVMe SSD</a>
    </div>
    """
    priced_rows = cli.parse_cards(two_priced_html, limit=10)
    require(len(priced_rows) == 3, f"expected 3 cards: {priced_rows}")
    require(
        priced_rows[0]["code"] == "SSD101"
        and priced_rows[0]["price_nzd"] == 149.0
        and priced_rows[0]["image"] == "https://www.pbtech.co.nz/img/101.jpg",
        f"priced card 1 wrong: {priced_rows[0]}",
    )
    require([row["code"] for row in priced_rows] == ["SSD101", "SSD102", "SSD103"], f"card order wrong: {priced_rows}")

    # 1c. Cards where prices precede their product anchors: all cards returned, card 1 priced.
    price_before_anchor_html = """
    <div class="products-grid">
      <div class="item">
        <div class="ginc"><span class="full-price">$11.00</span></div>
        <a data-product-code="SSD201" href="/product/SSD201">Budget 500GB NVMe SSD</a>
      </div>
      <div class="item">
        <div class="ginc"><span class="full-price">$22.00</span></div>
        <a data-product-code="SSD202" href="/product/SSD202">Standard 1TB NVMe SSD</a>
      </div>
      <div class="item">
        <a data-product-code="SSD203" href="/product/SSD203">Unpriced 2TB NVMe SSD</a>
      </div>
    </div>
    """
    before_rows = cli.parse_cards(price_before_anchor_html, limit=10)
    require(len(before_rows) == 3, f"expected 3 price-before-anchor cards: {before_rows}")
    require(
        before_rows[0]["code"] == "SSD201" and before_rows[0]["price_nzd"] == 11.0,
        f"price-before-anchor card 1 wrong: {before_rows[0]}",
    )
    require([row["code"] for row in before_rows] == ["SSD201", "SSD202", "SSD203"], f"card order wrong: {before_rows}")

    test_card_price_scope_fixtures()
    test_card_price_regression_table()

    # 2. --limit 0 returns empty list, not 1 item.
    require(cli.parse_cards(cards_html, limit=0) == [], "parse_cards(limit=0) should return []")

    # 3. parse_product handles both double-quoted and single-quoted attributes.
    detail_html = """
    <html><head><meta property="og:image" content="https://www.pbtech.co.nz/img/hdd.jpg"></head>
    <body>
      <span class="ginc"><span>$</span><span>149</span><span>.95</span></span>
      <h1 class="np_title">Example SSD</h1>
      <h3 class="np_title">1TB M.2</h3>
      <span class="fw-semibold">Brand:</span><span>ExampleCo</span>
    </body></html>
    """
    prod = cli.parse_product(detail_html, "https://www.pbtech.co.nz/product/HDDTGM0050")
    require(prod["price_nzd"] == 149.95, f"double-quoted ginc price not parsed: {prod}")
    require(prod["image"] == "https://www.pbtech.co.nz/img/hdd.jpg", f"double-quoted og:image not parsed: {prod}")

    # 4. cmd_product normalises leading '/product/' without producing '/product//product/...'.
    fetched: list[str] = []

    def fake_fetch(url: str):
        fetched.append(url)
        return detail_html, url

    with mock.patch.object(cli, "fetch", side_effect=fake_fetch):
        with mock.patch.object(cli, "output"):
            cli.cmd_product(type("Args", (), {"code_or_url": "/product/HDDTGM0050", "json": True})())
    require(
        fetched == ["https://www.pbtech.co.nz/product/HDDTGM0050"],
        f"cmd_product mangled relative /product/ path: {fetched!r}",
    )

    # 5. parse_stores works regardless of Bootstrap column classes and tolerates malformed coords.
    stores_html = """
    <div class="col-md-4 stores card" data-coord="[-36.85, 174.76]">
      <h3 class="store-name">Auckland Central</h3>
      <h4 class="card-subtitle">123 Queen St, Auckland</h4>
      <a href="stores/auckland">Details</a>
    </div>
    <div class="col-md-4 stores card" data-coord="[bad, coord]">
      <h3 class="store-name">Wellington</h3>
      <h4 class="card-subtitle">456 Lambton Quay, Wellington</h4>
      <a href="stores/wellington">Details</a>
    </div>
    <footer></footer>
    """
    stores = cli.parse_stores(stores_html, limit=10)
    require(len(stores) == 2, f"parse_stores failed on updated grid classes: {stores}")
    require(stores[0]["name"] == "Auckland Central" and stores[0]["latitude"] == -36.85, f"store 0 wrong: {stores[0]}")
    require(stores[1]["name"] == "Wellington" and stores[1]["latitude"] is None, f"store 1 bad-coord handling wrong: {stores[1]}")


def test_card_price_scope_fixtures() -> None:
    def link(code):
        return f'<a data-product-code="{code}" href="/product/{code}">Example {code}</a>'

    def price(amount):
        return f'<div class="ginc"><span class="full-price">${amount}.00</span></div>'

    a, pa = link("AAA"), price(11)
    # Rows asserting per-card price isolation were removed with the card-scoping logic.
    for name, body, expected in (
        ("unmarked card with trailing external GST-inclusive price",
         f'<div class="results"><div>{a}{pa}</div><div role="banner">Delivery from {price(5)}</div></div>',
         [("AAA", 11.0)]),
        ("article card with nested title and split price",
         f'<article class="product-card"><div><h2>{a}</h2></div>'
         '<span class="price-dollar">$11</span><span class="price-cents">.25</span></article>',
         [("AAA", 11.25)]),
    ):
        actual = [(row["code"], row["price_nzd"]) for row in cli.parse_cards(body)]
        require(actual == expected, f"{name}: expected {expected}, got {actual}")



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
