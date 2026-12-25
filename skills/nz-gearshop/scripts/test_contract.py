#!/usr/bin/env python3
"""Check Gearshop commands against local responses."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, args, data):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[data]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def checks():
    check_fixture()
    query = ["suggest", "sample & bag"]
    variants = ["variants", "sample-bag"]
    info = run(0, query, SAMPLE["suggest"])["meta"]
    assert "sample+%26+bag" in info["source_url"] and info["total"] is None and not info["paging_complete"]
    product = SAMPLE["product"]
    assert run(0, variants, product)["meta"]["total"] == 2
    run(2, ["variants", "../cart"], None)
    run(2, ["suggest", " "], None)
    nothing = {"resources": {"results": {"products": []}}}
    assert "unknown" in run(0, query, nothing)["meta"]["note"].lower()
    run(6, query, dict(nothing, error={"message": "Service unavailable"}))
    run(6, query, dict(nothing, errors=["Service unavailable"]))
    run(6, query, {"resources": {"results": {"products": [], "message": "Try later"}}})
    run(2, variants, cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(6, query, {})
    for mutation in ({"available": "false"}, {"id": 12}, {"options": []}, {"price": None}, {"price": 12.05}):
        bad = deepcopy(product)
        bad["variants"][0].update(mutation)
        run(6, variants, bad)
    for mutation in ({"variants": []}, {"price_min": 0}, {"available": False}, {"published_at": ""},
                     {"handle": "other"}, {"variants": product["variants"][1:]}):
        run(6, variants, {**product, **mutation})
    free = deepcopy(product)
    free["price_min"] = free["variants"][0]["price"] = 0
    assert run(0, variants, free)["results"][0]["price_nzd"] == "0.00"
    run(4, query, cli.nzfetch.Blocked("403"))
    run(5, variants, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, query, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["product suggestions", "variant options", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
