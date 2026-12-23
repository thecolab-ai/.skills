#!/usr/bin/env python3
"""Offline SmartHome Australia prices and option stock messages checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for key in ("</html>", "AUD", "TEST", "data-product_variations", "display_price", "is_in_stock",
                    "Black", 'value="white"', "699.00", "variation_is_active"):
            fetch.return_value = PAGE.replace(key, "" if key == "Black" else "changed", 1)
            assert run(ITEM)[0] == 6, key
        fetch.return_value = PAGE.replace('"price":', '"priceValidUntil":"2020-01-01","price":')
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("In stock", "Out of stock", 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("In stock", "")
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["stock_message"] is None and doc["meta"]["stock_discrepancy"]
        fetch.return_value = PAGE.replace("Out of stock", "")
        assert run(ITEM)[0] == 6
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
