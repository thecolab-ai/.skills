#!/usr/bin/env python3
"""Check Lifely parsing, failures and common contracts offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlunsplit

import cli
from smoke_test import SAMPLE, PAGE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def selector_checks():
    original = SAMPLE["product"]
    first, second = original["variants"]
    doubled = dict(second, title=second["title"].replace("Light Green", "Light  Green"))
    spaced = {"product": dict(original, variants=[first, doubled])}
    sold = (PAGE.replace('value="43082843389994"', 'disabled value="43082843389994"')
            .replace("Light Green - $", "Light Green - Sold out - $")
            .replace('data-stock-type="Pre Order">Pre-Order', 'data-stock-type="Out of Stock">Out of Stock'))
    with patch.object(cli.nzfetch, "fetch_json") as feed, patch.object(cli.nzfetch, "fetch_text") as page:
        codes = []
        for feed.return_value, page.return_value in ((spaced, PAGE), (SAMPLE, sold), (spaced, sold)):
            code, doc = run(PRODUCT)
            codes.append(code)
            if code == 0:
                row = doc["results"][1]
                assert row["stock_label"] == ("Out of Stock" if page.return_value == sold else "Pre-Order")
                assert row["price_aud"] == "657.00"
        assert codes == [0, 0, 0], codes
        for wrong in ("Available", "Sold today"):
            page.return_value = sold.replace("Sold out", wrong)
            assert run(PRODUCT)[0] == 6
        page.return_value = sold.replace("Light Green", "Dark Green")
        assert run(PRODUCT)[0] == 6


def unlabelled_checks():
    original = SAMPLE["product"]
    item = original["variants"][0]
    page = PAGE.split('<option value=')[0] + "</select></html>"
    with patch.object(cli.nzfetch, "fetch_json") as feed, patch.object(cli.nzfetch, "fetch_text") as source:
        codes = []
        for kind, title, amount in (("Gift Card", "50.00", "50.00"),
                                    ("Little Lifely Fabric Swatches", "Default Title", "0.00")):
            variant = dict(item, price=amount, title=title)
            feed.return_value = {"product": dict(original, product_type=kind, variants=[variant])}
            source.return_value = page.replace("Sleeper Chair Bed / Denim - $602.00", title + " - $" + amount)
            code, doc = run(PRODUCT)
            codes.append(code)
            if not code:
                assert not doc["meta"]["complete"] and doc["results"][0]["stock_label"] is None
                assert doc["results"][0]["price_aud"] == amount
            source.return_value = source.return_value.replace("$" + amount, "$1.00")
            assert run(PRODUCT)[0] == 6
        assert codes == [0, 0], codes
        source.return_value = page
        feed.return_value = {"product": dict(original, product_type="Sofa Bed", variants=[item])}
        assert run(PRODUCT)[0] == 6


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_json") as search, patch.object(cli.nzfetch, "fetch_text") as product:
        for args in (["product", "../cart"], ["search", " "], SEARCH + ["--page", "2"], SEARCH + ["--limit", "11"]):
            assert run(args)[0] == 2
        product.assert_not_called()
        search.assert_not_called()
        search.return_value = {"resources": {"results": {"products": []}}, "errors": ["Service unavailable"]}
        assert run(SEARCH)[0] == 6
        search.return_value = {"resources": {"results": {"products": []}}}
        code, empty = run(SEARCH)
        assert code == 0 and empty["results"] == []
        search.return_value = {"resources": {"results": {"products": [], "message": "Try later"}}}
        assert run(SEARCH)[0] == 6
        search.return_value = {}
        assert run(SEARCH)[0] == 6

        search.return_value = SAMPLE
        for key in ("Pre-Order", "43082843389994", "602.00", "selected", "AUD", "</html>"):
            product.return_value = PAGE.replace(key, "changed")
            assert run(PRODUCT)[0] == 6, key
        product.return_value = PAGE
        assert run(["product", "different"])[0] == 6
        for override in ({"variants": []}, {"updated_at": "yesterday"}, {"updated_at": "2021-01-01"}):
            search.return_value = {"product": {**SAMPLE["product"], **override}}
            assert run(PRODUCT)[0] == 6
        search.return_value = {"product": {**SAMPLE["product"], "updated_at": "2001-01-01T10:00:00+10:00"}}
        code, old = run(PRODUCT)
        assert not code and old["meta"]["latest_data"] is None and old["meta"]["price_stock_as_of"] is None
        search.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(SEARCH)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        product.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(PRODUCT)[0] == 4
        product.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(PRODUCT)[0] == 5
        redirected = cli.nzfetch.FetchError("Outbound host refused")
        redirected.refused_redirect = urlunsplit(("https", "lifelyhome.co.nz", f"/products/{PRODUCT[1]}", "", ""))
        product.side_effect = redirected
        code, doc = run(PRODUCT)
        assert code == 5 and "New Zealand site" in doc["error"]["message"]
        assert product.call_args.kwargs["allowed_hosts"] == {cli.HOST}
        redirected.refused_redirect = "https://example.invalid/"
        assert run(PRODUCT)[0] == 6
        product.side_effect = cli.nzfetch.UnexpectedReply("HTTP 404")
        product.side_effect.status = 404
        assert run(PRODUCT)[0] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        selector_checks()
        unlabelled_checks()
        hostile_checks()
        result["checks"].extend(["product", "suggestions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
