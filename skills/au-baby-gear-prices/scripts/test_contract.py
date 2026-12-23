#!/usr/bin/env python3
"""Offline two-shop tests including partial suggestions and upstream failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, ROOT, fixture
from contract_test import audit_skill


def check(args, replies, code=0):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(tuple(f"https://{host}/" for _, host in cli.SHOPS))
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def scenarios():
    fixture()
    search = ["search", "pram"]
    compare = ["compare", "sample-pram", "sample-pram-bundle"]
    empty = {"resources": {"results": {"products": []}}}
    result = check(search, [empty, SAMPLE["search"]])
    assert not result["meta"]["paging_complete"]
    assert result["results"][0]["shop"] == "Baby Kingdom"
    assert result["meta"]["sources"][0]["returned"] == 0
    check(search, [empty, empty], 2)
    check(search, [empty, {}], 6)
    check(search + ["--page", "2"], [], 2)
    check(["compare", "x", "../wrong"], [], 2)
    left, right = SAMPLE["village"], SAMPLE["kingdom"]
    result = check(compare, [left, right])
    assert result["meta"]["total"] == 4 and result["meta"]["paging_complete"]
    assert result["meta"]["sources"][1]["latest_data"].startswith("2026-03-18")
    check(compare, [left, left], 6)
    check(compare, [left, cli.nzfetch.FetchError("offline")], 5)
    check(compare, [cli.nzfetch.Blocked("403")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(compare, [left, limited], 4)["error"]["retry_after"] == "120"
    for field, value in (("price_currency", "NZD"), ("price", "100"), ("id", 21), ("product_id", 202),
                         ("updated_at", "2099-01-03T11:00:00+11:00"), ("barcode", 123456789)):
        changed = deepcopy(right)
        changed["product"]["variants"][0][field] = value
        check(compare, [left, changed], 6)
    for count in (0, 125):
        changed = deepcopy(right)
        changed["product"]["variants"] *= count
        check(compare, [left, changed], 6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        report["checks"].append("suggestions, two retailers, barcodes, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
