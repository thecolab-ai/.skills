#!/usr/bin/env python3
"""Check sale and regular prices and a single live product."""
import json
from pathlib import Path

import cli

HANDLE = "cerave-moisturising-lotion-473ml"
BASE = cli.product_url("example")


def page(i=0):
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())[i]
    sku, current, previous = data["sku"], data["price"], data["compare"]
    sale = 'class="price__sale"' if previous else ""
    crossed = f'<s class="text-sm">${previous}</s>' if previous else ""
    price = (f'<div class="price" data-price="{current.replace(".", "")}" '
             f'data-compare-at-price="{(previous or current).replace(".", "")}">'
             f'<div {sale}><span>${current}</span>{crossed}</div></div>')
    offer = {"@type": "Product", "url": BASE, "offers": [
        {"@type": "Offer", "sku": sku, "price": data["offer"], "priceCurrency": "NZD"}]}
    return f"""<html><link rel="canonical" href="{BASE}">
    <script>Shopify.currency = {{"active":"NZD"}};</script>
    <main><h1 class="product-template__title test">Test &amp; Sample</h1>
    <span x-text="$store.product.selectedVariant.sku">{sku}</span>
    <div class="product-template__price">{price}
    <div class="product-template__instalments">$9.60</div></div>
    <div><span class="sticky-atc__title">Test &amp; Sample</span>
    <span class="sticky-atc__price" id="sticky-atc-price">{price}</span></div>
    <div class="sticky-atc__action"></div></main>
    <script type="application/ld+json">{json.dumps(offer)}</script></html>"""


def fixture():
    sale = cli.parse(page(), BASE)
    assert sale["title"] == "Test & Sample" and sale["sku"] == "20032239"
    assert sale["displayed_nzd"] == "38.40" and sale["crossed_out_nzd"] == "47.99"
    assert sale["prices_differ"] and sale["structured_nzd"] == "47.99"
    regular = cli.parse(page(1), BASE)
    assert regular["crossed_out_nzd"] is None and regular["prices_differ"] is False
    assert regular["displayed_nzd"] == "58.00"


def main():
    fixture()
    print("[PASS] fixture: regular, sale and differing offer")
    data = cli.lookup([HANDLE])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return error["code"]
    assert data["results"][0]["displayed_nzd"] and not data["meta"]["partial"]
    print("[PASS] live SKU", data["results"][0]["sku"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
