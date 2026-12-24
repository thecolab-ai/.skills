#!/usr/bin/env python3
"""Exercise the retail feed and failure handling offline."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    doc = check_fixture()
    with patch.object(cli.nzfetch, "fetch_json", return_value=doc) as fetch:
        assert cli.request([" "])["error"]["code"] == 2
        fetch.assert_not_called()
        assert all(r["variant_updated_at"] is None for r in cli.request(ARGS)["results"])
        del doc["products"][0]["variants"][0]["updated_at"]
        assert cli.request(ARGS)["results"]
        assert cli.request(["unknown"])["error"]["code"] == 2
        fetch.return_value = {"products": doc["products"][:0]}
        empty = cli.request(ARGS)
        assert "error" not in empty and empty["results"] == []
        assert "No products listed" in empty["meta"]["warning"]
        assert_empty_text(cli.main, ARGS, "No products listed")
        for broken in ({}, dict(doc, next_page=2), {"products": doc["products"] * cli.LIMIT}):
            fetch.return_value = broken
            assert cli.request(ARGS)["error"]["code"] == 6
        for key, value in (("id", 22), ("product_id", 9), ("title", ""), ("available", "true"),
                           ("price", "0.00"), ("price", 2850)):
            fetch.return_value = deepcopy(doc)
            fetch.return_value["products"][0]["variants"][1][key] = value
            data = cli.request(ARGS)
            assert not data["results"] and data["error"]["code"] == 6
        del fetch.return_value["products"][0]["variants"][0]["price"]
        assert cli.request(ARGS)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("pack_prices_and_network_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
