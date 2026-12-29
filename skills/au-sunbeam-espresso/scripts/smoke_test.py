#!/usr/bin/env python3
"""Reduced model facts with a two-page grid and one live lookup."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = (ROOT / "tests/fixtures/product.html").read_text()


def page(number, sku, slug, amount):
    url = cli.URL if number == 1 else cli.URL + "?p=2"
    link = cli.ROOT + "/" + slug
    following = f'<link rel="next" href="{cli.URL}?p=2" />' if number == 1 else ""
    return f"""<html><link rel="canonical" href="{url}" />{following}
Items <span class="toolbar-number">{number}</span>-<span class="toolbar-number">{number}</span>
of <span class="toolbar-number">2</span>
<li class="item product product-item simple non-banner">
<a class="product-item-link" href="{link}">
<h2 class="product name product-item-name">{sku}</h2></a>
<div class="product sku product-item-sku" tabindex="0">{sku}</div>
<div data-bv-product-id="{sku}" data-bv-redirect-url="{link}"></div>
<span data-price-amount="{amount}" data-price-type="finalPrice">
<span class="price">AUD {amount:,.2f}</span></span></li></html>"""


FIRST = page(1, "EMP2000BK", "pixl-espresso-machine-black", 179)
LAST = page(2, "EAP8500BK", "origins-autoluxe-fully-auto-espresso-machine", 1099)


def invoke(*args, pages=(FIRST, LAST, PRODUCT), expected=0):
    with patch.object(cli, "fetch", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    return doc


def fixtures():
    m = invoke()["meta"]
    assert m["returned"] == m["total"] == 2 and m["paging_complete"] and not m["partial"]
    result = invoke("eap8500bk")
    row, = result["results"]
    assert row["price_aud"] == "1099.00" and row["specifications"]["Dimensions"] == "360 x 350 x 310mm"
    assert row["specifications"]["Water Tank"] == "1.8L" and not result["meta"]["partial"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced pages and measurements")
    data = cli.lookup(["EM5300"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data or data["meta"]["partial"]:
        print("[FAIL] live", data.get("error", data["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live EM5300 AUD", data["results"][0]["price_aud"])
