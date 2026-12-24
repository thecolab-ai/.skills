#!/usr/bin/env python3
"""Offline tests for monetary units, exact codes, paging and failures."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def cases():
    doc = check_fixture()
    with patch.object(cli.nzfetch, "fetch_json", return_value=doc) as fetch:
        for args in (["search", " "], ["code", " "], ["search", "sample", "--page", "0"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = {"status": 200, "body": [], "headers": {"X-WP-Total": 0, "X-WP-TotalPages": 0}}
        assert cli.request(ARGS)["error"]["code"] == 2
        page = deepcopy(doc)
        page["headers"] = {"X-WP-Total": 11, "X-WP-TotalPages": 2,
                           "Link": f'<{cli.URL}?page=1#038;per_page=10>; rel="prev"'}
        fetch.return_value = page
        more = ["search", "sample", "--page", "2", "--json"]
        assert cli.request(more)["meta"]["partial"]
        assert cli.request(ARGS)["error"]["code"] == 6
        page["headers"]["Link"] = ""
        assert cli.request(more)["error"]["code"] == 6
        for key, value in (("price", "45.00"), ("currency_code", "NZD"), ("currency_minor_unit", 3),
                           ("sale_price", "44"), ("price_range", {}), ("regular_price", "0"),
                           ("on_sale", False), ("is_in_stock", 1), ("type", "variable"), ("sku", "84-00001")):
            fetch.return_value = deepcopy(doc)
            row = fetch.return_value["body"][0]
            target = row if key in row else row["prices"]
            target[key] = value
            result = cli.request(ARGS)
            assert result["error"]["code"] == 6 and not result["results"]
        duplicate = deepcopy(doc)
        duplicate["body"].append(dict(duplicate["body"][0], id=14))
        duplicate["headers"]["X-WP-Total"] = 2
        fetch.return_value = duplicate
        assert cli.request(["search", "sample"])["error"]["code"] == 6
        fetch.return_value = {"status": 403}
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("sale_prices_pages_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
