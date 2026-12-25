#!/usr/bin/env python3
"""Check Highgrove parsing, failures and common contracts offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PAGE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_json") as search, patch.object(cli.nzfetch, "fetch_text") as product:
        for args in (["product", "../cart"], ["search", " "], SEARCH + ["--page", "2"], SEARCH + ["--limit", "11"]):
            assert run(args)[0] == 2
        product.assert_not_called()
        search.assert_not_called()
        search.return_value = {"resources": {"results": {"products": []}}}
        code, empty = run(SEARCH)
        assert code == 0 and empty["results"] == [] and "No suggestions" in empty["meta"]["note"]
        search.return_value = {"resources": {"results": {"products": [], "message": "Try later"}}}
        assert run(SEARCH)[0] == 6
        search.return_value = {"resources": {"results": {"products": []}}, "errors": ["Service unavailable"]}
        assert run(SEARCH)[0] == 6
        search.return_value = {}
        assert run(SEARCH)[0] == 6

        search.return_value = SAMPLE
        for key in ("</html>", "<td>", "</tr>", "PRODUCT CODE", "AUD", "OL112-CH",
                    "$79.00", "canonical", "Sale price", "application/ld+json"):
            product.return_value = PAGE.replace(key, "changed", 1)
            assert run(PRODUCT)[0] == 6, key
        product.return_value = PAGE.replace("SIZE", "DIMENSIONS")
        assert run(PRODUCT)[0] == 6
        product.return_value = PAGE.replace("243mm", "")
        code, doc = run(PRODUCT)
        assert not code and not doc["meta"]["complete"]
        assert doc["results"][0]["specifications"]["SIZE"] is None
        before, _, after = PAGE.partition("<product-price>")
        product.return_value = (before + "<product-price>$1,249.00" +
                                after[after.index("</product-price>"):].replace("79.00", "1249.00"))
        code, doc = run(PRODUCT)
        row, = doc["results"]
        assert not code and row["price_aud"] == "1249.00" and row["regular_price_aud"] is None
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


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["product", "suggestions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
