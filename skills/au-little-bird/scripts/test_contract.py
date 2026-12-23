#!/usr/bin/env python3
"""Offline repository, parser and failure contracts."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PRODUCT, SAMPLE, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    sample = json.loads(SAMPLE.read_text())
    with patch.object(cli.nzfetch, "fetch_json") as fetch:
        for argv in (["search", " "], ["product", "../orders"], ["search", "pi", "--page", "0"],
                     ["search", "pi", "--invalid"]):
            assert run(argv + ["--json"])[0] == 2
        fetch.assert_not_called()
        fetch.return_value = {"products": [], "meta": {"total": 0, "total_pages": 0, "page": 2, "per_page": 2}}
        assert run(SEARCH)[0] == 2
        fetch.return_value = sample["search"]
        fetch.return_value["products"].pop()
        assert run(SEARCH)[0] == 6
        fetch.return_value = sample["detail"]
        assert run(["product", "wrong", "--json"])[0] == 6
        row = fetch.return_value["product"]["variants"][0]
        for key in ("price_currency", "price", "sku", "available_quantity", "in_stock"):
            value = row.pop(key)
            assert run(PRODUCT)[0] == 6
            row[key] = value
        fetch.return_value["product"]["variants"] = []
        assert run(PRODUCT)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(PRODUCT)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(SEARCH)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(PRODUCT)[0] == 5
        fetch.side_effect = cli.nzfetch.UnexpectedReply("HTTP 404")
        fetch.side_effect.status = 404
        assert run(PRODUCT)[0] == 2


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["product", "pagination", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
