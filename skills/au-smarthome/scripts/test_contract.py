#!/usr/bin/env python3
"""Offline SmartHome Australia prices and option stock messages checks."""
import html
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    for final, expected in ((cli.ROOT + ITEM, 0), (cli.ROOT + "another/", 6)):
        redirected = PAGE.replace(cli.ROOT + ITEM + "/", cli.ROOT + ITEM)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(redirected.encode(), "text/html", final)):
            assert run(ITEM)[0] == expected
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        fetch.return_value = PAGE + '<link rel = "nofollow NEXT" href="?p=2">'
        assert run(ITEM)[0] == 6
        for key in ("</html>", "AUD", "TEST", "data-product_variations", "699.00"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for key in ("display_price", "is_in_stock", "Black", 'value="white"', "variation_is_active",
                    "Out of stock", "In stock"):
            fetch.return_value = PAGE.replace(key, "" if key in ("Black", "Out of stock") else "changed", 1)
            code, doc = run(ITEM)
            assert not code and doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1, key
            bad = "black" if key in ("Black", "Out of stock") else "white"
            assert "TEST-" + bad in doc["meta"]["skipped"][0]
            assert len(doc["results"]) == 1 and bad not in doc["results"][0]["sku"]
        fetch.return_value = PAGE.replace("is_in_stock", "bad")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("[{", "[null,{", 1)
        code, doc = run(ITEM)
        assert not code and len(doc["results"]) == 2 and "option 1" in doc["meta"]["skipped"][0]
        fetch.return_value = PAGE.replace("/panel/", "/wall-panel/")
        assert run("“Wāll–Panel”")[0] == 0
        fetch.return_value = PAGE.replace('"price":', '"priceValidUntil":"2020-01-01","price":')
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("In stock", "Out of stock", 1)
        assert run(ITEM)[1]["meta"]["skipped_count"] == 1
        fetch.return_value = PAGE.replace("In stock", "")
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["stock_message"] is None and doc["meta"]["stock_discrepancy"]
        assert doc["results"][0]["is_in_stock"] is True
        for bad in (PAGE.replace("In stock", "Only 0 left in stock"),
                    PAGE.replace("White</option>", 'White</option><option value="white">Blue</option>'),
                    PAGE.replace("display_price&quot;:449", "display_price&quot;:" + "9" * 400)):
            fetch.return_value = bad
            code, doc = run(ITEM)
            assert not code and doc["meta"]["skipped_count"] == 1
            assert [r["sku"] for r in doc["results"]] == ["TEST-black"]
        sale = PAGE.replace("<bdi>$449.00</bdi> – <bdi>$699.00</bdi>",
                            '<del aria-hidden="true"><bdi>$699.00</bdi></del> <ins><bdi>$449.00</bdi></ins>')
        sale = sale.replace("display_price&quot;:699", "display_price&quot;:449")
        fetch.return_value = sale
        code, doc = run(ITEM)
        assert not code and all((r["price"], r["regular_price"]) == ("449.00", "699.00") for r in doc["results"])
        for key in ("</del>", "<ins>", "699.00", "449.00", '"price":449'):
            fetch.return_value = sale.replace(key, '"price":699' if key.startswith('"') else "1")
            assert run(ITEM)[0] == 6, key
        simple = PAGE.split("<form")[0] + "<script" + PAGE.split("<script")[1]
        simple = simple.replace("variable", "simple").replace(" – <bdi>$699.00</bdi>", "")
        fetch.return_value = simple.replace("</p>", '</p><p class="stock out-of-stock">Out of stock</p>')
        assert run(ITEM)[1]["results"][0]["price"] == "449.00"
        stock = '<p class="stock in-stock">In stock</p>'
        fetch.return_value = simple.replace("</p>", "</p>" + stock * 2)
        assert run(ITEM)[1]["results"][0]["stock_message"] == "In stock"
        fetch.return_value = fetch.return_value.replace("In stock", "Out of stock", 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = simple.replace("simple", "bundle").replace("<bdi>", "From: <bdi>")
        assert run(ITEM)[1]["results"][0]["stock_message"] is None
        bundle = fetch.return_value.replace('"price":449', '"price":0')
        fetch.return_value = bundle
        assert run(ITEM)[0] == 6
        data = {"base_price": 0, "prices": {"1": 449, "2": 520},
                "is_priced_individually": {"1": "yes", "2": "yes"}}
        components = '<div data-bundle_form_data="' + html.escape(json.dumps(data)) + '"></div>'
        for key, price in data["prices"].items():
            components += (f'<div data-bundled_item_id="{key}" data-product_title="Switch {key}" '
                           'data-visible="yes" data-type="simple"><div class="bundled_item_wrap">'
                           '<div class="bundled_item_cart_content"><div class="bundled_item_cart_details">'
                           f'<span>${price}.00 each</span>{stock}</div></div></div></div>')
        bundle = bundle.replace("</html>", components + "</html>")
        fetch.return_value = bundle
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["price"] == "449.00"
        assert doc["meta"]["bundle_items"][1] == dict(name="Switch 2", price="520.00", stock_message="In stock")
        fetch.return_value = bundle.replace("$520", "$510")
        meta = run(ITEM)[1]["meta"]
        assert meta["skipped_count"] == len(meta["bundle_items"]) == 1 and "Switch 2" in meta["skipped"][0]
        fetch.return_value = bundle.replace("$449.00 each", "$448.00 each")
        assert run(ITEM)[0] == 6
        # A broken optional extras table must not erase a verified nonzero parent offer.
        bad = bundle.replace("data-bundle_form_data=\"", "data-bundle_form_data=\"broken")
        fetch.return_value = bad
        assert run(ITEM)[0] == 6
        fetch.return_value = bad.replace('"price":0', '"price":449')
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["price"] == "449.00"
        assert doc["meta"]["partial"] and not doc["meta"]["bundle_items"]
        assert "component" in doc["meta"]["skipped"][0]
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["option prices and availability", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
