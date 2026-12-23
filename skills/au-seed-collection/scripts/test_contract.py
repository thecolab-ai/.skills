#!/usr/bin/env python3
"""Offline seed catalogue checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def packet_checks():
    related = ('<label class="_itmspec_listitm btn"><input data-variation="A4-03" checked>'
               '<span class="val">Packet 50 seeds</span><span data-price="2">$2.00</span></label>')
    quantity = (Path(__file__).resolve().parents[1] / "tests/fixtures/quantity.html").read_text()
    prefix, _, rest = PAGE.partition('<script type="application/ld+json">')
    raw, _, body = rest.partition("</script>")
    product = json.loads(raw)
    product["sku"] = "D3-01"
    product["offers"] = product["offers"][1]
    del product["offers"]["sku"]
    body = body.replace("A3-08_P", "D3-01").removesuffix("\n").removesuffix("</html>")
    before, _, after = body.partition("<label ")
    after = after.rpartition("</label>")[2]
    single = prefix + '<script type="application/ld+json">' + json.dumps(product) + "</script>" + before
    plain = '<span class="info">Standard seed packet, 225 seeds</span><div class="productprice regular">$1.50</div>'
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        code, doc = run(ITEM.upper())
        assert not code and doc["meta"]["source_url"] == cli.ROOT + ITEM
        fetch.return_value = PAGE.replace(ITEM, ITEM.upper(), 2)
        assert run(ITEM)[0] == 0
        for panel in (plain, quantity):
            fetch.return_value = single + panel + after + related + "</html>"
            code, doc = run(ITEM)
            assert not code and doc["meta"]["total_packets"] == 1
            row, = doc["results"]
            assert row["sku"] == "D3-01" and "225 seeds" in row["packet"] and row["price_aud"] == "1.50"
        for key in ('data-minqty="1"', 'data-sku="D3-01"', '$1.50</span>'):
            fetch.return_value = single + quantity.replace(key, "changed", 1) + after + related + "</html>"
            assert run(ITEM)[0] == 6


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another-product")[0] == 6
        for key in ("</html>", "2099", "checked", "data-variation", "title=\"May\"", "Sowing Depth",
                    "fa-check", "Germination", "InStock", "AUD", "$1.50", "A3-08_P", "Arid", "</td>"):
            fetch.return_value = PAGE.replace(key, "2001" if key == "2099" else "changed", 1)
            assert run(ITEM)[0] == 6, key
        fetch.return_value = PAGE.replace(">In Stock</span>", ">Out of Stock</span>")
        assert run(ITEM)[0] == 6
        fetch.return_value = fetch.return_value.replace("InStock", "OutOfStock")
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["displayed_stock"] == "Out of Stock"
        assert doc["results"][1]["displayed_stock"] is None
        fetch.return_value = PAGE.replace("InStock", "OutOfStock", 2)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("InStock", "OutOfStock", 1)
        code, doc = run(cli.ROOT + ITEM)
        assert code == 0 and doc["results"][1]["availability"] == "OutOfStock"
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
        packet_checks()
        hostile_checks()
        result["checks"].extend(["climate chart", "expired or conflicting offers", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
