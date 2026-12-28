#!/usr/bin/env python3
"""Check Garden Express parsing, failures and common contracts offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PAGE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_json") as search, patch.object(cli, "fetch_text") as product:
        for args in (["product", "../cart"], ["search", " "], SEARCH + ["--page", "2"], SEARCH + ["--limit", "11"]):
            assert run(args)[0] == 2
        product.assert_not_called()
        search.assert_not_called()
        blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
        search.return_value = dict(SAMPLE, errors=["unavailable"])
        assert run(SEARCH)[0] == 6
        search.return_value = dict(blank, error="maintenance")
        assert run(SEARCH)[0] == 6
        search.return_value = blank
        code, doc = run(SEARCH)
        assert not code and doc["results"] == [] and "No suggestions listed" in doc["meta"]["note"]
        with redirect_stdout(StringIO()) as out:
            assert cli.main(SEARCH) == 0 and "No suggestions listed" in out.getvalue()
        search.return_value = {}
        assert run(SEARCH)[0] == 6

        search.return_value = SAMPLE
        seasonal = (PAGE.replace("option selected", "option")
                    .replace("option disabled", "option selected disabled")
                    .replace("alert--pre_order", "alert--out_of_season")
                    .replace("Pre-Order</span></div>", "Out of Season</span></div>"))
        product.return_value = seasonal
        code, doc = run(PRODUCT)
        assert doc["meta"]["latest_data"] is None
        assert not code and doc["results"][1]["stock_label"] == "Out of Season"
        requested = PRODUCT + ["--variant", "53828616323256"]
        code, doc = run(requested)
        assert not code and doc["meta"]["returned"] == 1 and doc["meta"]["total"] == 2
        assert doc["results"][0]["variant_id"] == requested[-1]
        assert doc["results"][0]["stock_label"] == "Out of Season"
        assert product.call_args.args[0] == doc["results"][0]["url"] == doc["meta"]["product_page"]
        assert search.call_args.args[0].endswith(PRODUCT[1] + ".json")
        product.return_value = PAGE
        assert run(requested)[0] == 6
        assert run(PRODUCT + ["--variant", "1&other"])[0] == 2
        product.return_value = seasonal.replace("Out of Season", "In Stock")
        assert run(requested)[0] == 6
        assert run(PRODUCT)[1]["meta"]["skipped"] == ["53828616323256"]
        product.return_value = PAGE.replace("Pre-Order</span></div>", "Out of Season</span></div>")
        assert run(PRODUCT)[1]["meta"]["skipped"] == ["53828616290488"]
        product.return_value = PAGE.replace('{"53828616290488":', '{"53828616290488":"", "53828616290488":')
        assert run(PRODUCT)[0] == 6
        for key in ("Pre-Order</span></div>", "selected"):
            product.return_value = PAGE.replace(key, "" if key.startswith("Pre-Order") else "changed")
            assert run(PRODUCT)[0] == 6, key
        for key in ("11.90", "Sold Out", 'value="53828616323256"'):
            product.return_value = PAGE.replace(key, "changed")
            code, doc = run(PRODUCT)
            assert not code and doc["meta"]["skipped"] == ["53828616323256"]
            assert doc["results"][0]["price_aud"] == "36.00"
        product.return_value = PAGE.replace('data-blocked-states=""', 'data-blocked-states="NT"')
        assert run(PRODUCT)[1]["results"][0]["blocked_states"] == ["NT"]
        product.return_value = PAGE.replace("data-blocked-states", "missing")
        code, doc = run(PRODUCT)
        assert not code and not doc["meta"]["complete"] and doc["results"][0]["blocked_states"] is None
        search.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(SEARCH)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        product.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(PRODUCT)[0] == 4
        product.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(PRODUCT)[0] == 5
        product.side_effect = cli.nzfetch.UnexpectedReply("HTTP 404")
        product.side_effect.status = 404
        assert run(PRODUCT)[0] == 2


def check_partial():
    item = SAMPLE["resources"]["results"]["products"][0]
    good = dict(item, price_min="11.90", price_max="36.00")
    bad = dict(item, handle="broken")
    feed = {"resources": {"results": {"products": [good, bad, None, item]}}}
    with patch.object(cli, "fetch_json", return_value=feed) as fetch:
        assert run(["search", " ’ — "])[0] == 2
        assert run(["search", " ’ — ", "--literal"])[0] == 2
        fetch.assert_not_called()
        code, doc = run(["search", "Lemon–Lisbon", "--literal"])
        assert not code and "q=Lemon%E2%80%93Lisbon&" in doc["meta"]["source_url"]
        code, doc = run(["search", "“Lāmb’s–Ear”"])
        assert not code and "q=lambs+ear&" in doc["meta"]["source_url"]
        assert doc["meta"]["skipped"] == ["broken", "suggestion 3", item["handle"]]
        assert doc["meta"]["skipped_count"] == 3 and "broken" in doc["meta"]["note"]
        assert "currency unconfirmed" in doc["meta"]["note"]
        row, = doc["results"]
        assert row["price_min"] == "11.90" and row["price_max"] == "36.00"
        feed["resources"]["results"]["products"] = [dict(good, price_max="1.00")]
        assert "price_max" not in run(SEARCH)[1]["results"][0]
        feed["resources"]["results"]["products"] = [bad]
        assert run(SEARCH)[0] == 6
    page = PAGE + '<div class="ge-supplied-as text-base" data-ge-supplied-as>Supplied as dormant bulbs</div>'
    first, second = SAMPLE["product"]["variants"]
    with patch.object(cli, "fetch_json") as fetch, patch.object(cli, "fetch_text", return_value=page):
        for variants in ([first, dict(second, sku=None)], [first, None], [first], [first, dict(second, price_currency="NZD")]):
            fetch.return_value = {"product": dict(SAMPLE["product"], variants=variants)}
            code, doc = run(PRODUCT)
            assert not code and doc["meta"]["total"] == 2 and not doc["meta"]["complete"]
            assert doc["meta"]["skipped_count"] == 1 and "53828616323256" in doc["meta"]["note"]
            row, = doc["results"]
            assert row["sku"] == first["sku"] and row["supplied_as"] == "Supplied as dormant bulbs"
        fetch.return_value = {"product": dict(SAMPLE["product"], variants=[{}])}
        assert run(PRODUCT)[0] == 6


def check_duplicate_variant():
    first, second = SAMPLE["product"]["variants"]
    feed = {"product": dict(SAMPLE["product"], variants=[dict(first, sku="WRONG"), first, second])}
    with patch.object(cli, "fetch_json", return_value=feed), patch.object(cli, "fetch_text", return_value=PAGE):
        code, doc = run(PRODUCT)
        assert not code and [r["sku"] for r in doc["results"]] == [second["sku"]]
        assert doc["meta"]["skipped"] == [str(first["id"])] and doc["meta"]["total"] == 2
        assert run(PRODUCT + ["--variant", str(first["id"])])[0] == 6


def check_product_error():
    with patch.object(cli, "fetch_json", return_value=dict(SAMPLE, errors=["unavailable"])), \
            patch.object(cli, "fetch_text", return_value=PAGE):
        assert run(PRODUCT)[0] == 6


def check_selection():
    requested = PRODUCT + ["--variant", "53828616290488"]
    with patch.object(cli, "fetch_json", return_value=SAMPLE), patch.object(cli, "fetch_text") as fetch:
        for page in (PAGE.replace(" selected ", ' data-selected="false" '),
                     PAGE.replace(" selected value=", " selected data-value=")):
            fetch.return_value = page
            assert run(requested)[0] == 6


def check_redirects():
    url = cli.SITE + "/search/suggest.json?"
    query = "resources[limit]=5&resources[type]=product&resources[options][fields]=title,variants.sku"
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for target, code in ((url + query + "&q=rare%20item", 0), (url + query, 6),
                             (url + query + "&q=other", 6), (url + "q=rare+item", 6),
                             (cli.SITE + "/?" + query + "&q=rare+item", 6)):
            fetch.return_value = (body, "application/json", target)
            assert run(["search", "rare item"])[0] == code
        for bad in (b"", b"<html>Maintenance</html>",
                    b'{"resources":{"results":{"products":[{}],"products":[]}}}'):
            fetch.return_value = (bad, "application/json", url + query + "&q=rare+item")
            assert run(["search", "rare item"])[0] == 6


if __name__ == "__main__":
    check_product_error()
    check_selection()
    check_duplicate_variant()
    check_partial()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["product", "suggestions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
