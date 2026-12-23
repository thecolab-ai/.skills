#!/usr/bin/env python3
"""Check Mwave parsing, failures and common contracts offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_json") as search, patch.object(cli.nzfetch, "fetch_text") as product:
        for args in (["product", "../cart"], ["search", " "], SEARCH + ["--page", "2"], SEARCH + ["--limit", "11"]):
            assert run(args)[0] == 2
        product.assert_not_called()
        search.assert_not_called()
        search.return_value = {"resources": {"results": {"products": []}}}
        assert run(SEARCH)[0] == 2
        search.return_value = {}
        assert run(SEARCH)[0] == 6
        for key in ("priceCurrency", "SKU AC81857", "1599.00", "published_at"):
            product.return_value = PAGE.replace(key, "changed")
            assert run(PRODUCT)[0] == 6
        block = PAGE[PAGE.index("<div id="):]
        for page in (PAGE.replace(block, ""), PAGE + block.replace("Available at Supplier", "In stock at Mwave")):
            product.return_value = page
            code, doc = run(PRODUCT)
            assert not code and not doc["meta"]["complete"] and doc["results"][0]["stock_message"] is None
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
