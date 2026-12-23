#!/usr/bin/env python3
"""Offline SunshowerOnline irrigation prices checks."""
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
        for key in ("</html>", "AUD", "SKU: B/100", "variation_id", "data-product_variations", "display_price",
                    "ac-header__product-description", "ac-header__price", "price-line-through", "?ref=2", "38.61"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for key, value in (("In stock", "Gone"), ('variation-id="2"', 'variation-id="1"'), ("38.61", "38.64")):
            fetch.return_value = PAGE.replace(key, value, 1)
            assert run(ITEM)[0] == 6
        special = PAGE.replace("<span>In stock", "<span> SPECIAL </span> <span>In stock")
        fetch.return_value = special
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["availability"] == "in stock"
        for other in (special.replace("In stock", "Out of stock"), special.replace("SPECIAL", "Unknown")):
            fetch.return_value = other
            assert run(ITEM)[0] == 6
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
        result["checks"].extend(["irrigation pack pricing", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
