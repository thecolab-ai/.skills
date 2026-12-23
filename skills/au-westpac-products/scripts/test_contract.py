#!/usr/bin/env python3
"""Offline Westpac product list, detail and failure checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TODAY, check_fixtures


def invoke(args, replies, expected):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = TODAY
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        assert [c.kwargs["headers"]["x-v"] for c in fetch.call_args_list] == ["5", "7"][:len(replies)]
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        return result


def check():
    products, detail = check_fixtures()
    args = ["detail", "SavLife"]
    listing = invoke(["list", "--match", "life"], [products], 0)
    assert listing["meta"]["total"] == 1 and listing["results"][0]["productId"] == "SavLife"
    assert invoke(args, [products, detail], 0)["results"] == [detail["data"]]
    invoke(["list", "--match", "unlisted"], [products], 2)
    invoke(["detail", "../foreign"], [products], 2)
    for field, value in [("totalRecords", 0), ("totalRecords", 3), ("totalPages", 2)]:
        bad = deepcopy(products)
        bad["meta"][field] = value
        invoke(["list"], [bad], 6)
    stale = deepcopy(products)
    for row in stale["data"]["products"]:
        row["lastUpdated"] = "2024-01-01T00:00:00Z"
    invoke(["list"], [stale], 6)
    for field, value in [("productId", "other"), ("lastUpdated", "old"), ("depositRates", [{}]),
                         ("lendingRates", [{"lendingRateType": "OTHER", "rate": "4%"}])]:
        bad = deepcopy(detail)
        bad["data"][field] = value
        invoke(args, [products, bad], 6)
    variable = deepcopy(detail)
    fee = variable["data"]["fees"][0]
    fee.update(feeMethodUType="variable", variable={}, additionalInfo="Merchant sets fee")
    del fee["fixedAmount"]
    invoke(args, [products, variable], 0)
    fee.clear()
    fee.update(name="Break Cost Fee", feeType="EVENT", feeMethodUType="variable", variable={})
    assert invoke(args, [products, variable], 0)["results"][0]["fees"][0] == fee
    del fee["variable"]
    invoke(args, [products, variable], 6)
    fee.update(feeMethodUType="fixedAmount", fixedAmount={})
    invoke(args, [products, variable], 6)
    invoke(args, [cli.nzfetch.Blocked("blocked")], 4)
    invoke(args, [cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, [products, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["product list", "detail", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
