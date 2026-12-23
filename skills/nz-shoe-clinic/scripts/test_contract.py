#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, fixture

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.BASE + "/")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    sample = fixture()
    search = ["search", "shoe"]
    product = ["product", "sample-shoe"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    result = run(product, [sample["detail"], sample["ajax"]], 0)
    assert result["meta"]["latest_data"] == "2026-07-14T20:01:03+12:00"
    assert result["meta"]["total"] == 2
    selected = run(product + ["--size", "8.5usm"], [sample["detail"], sample["ajax"]], 0)
    assert selected["meta"]["returned"] == 1 and selected["meta"]["total"] == 2
    assert selected["results"][0]["width"] == "Standard (D)"
    assert not selected["results"][0]["available_online"]
    run(product + ["--size", "8.5"], [sample["detail"], sample["ajax"]], 2)
    bad = deepcopy(sample["ajax"])
    bad["tags"] = []
    assert run(product, [sample["detail"], bad], 0)["results"][0]["width"] is None
    bad["options"][0]["values"].pop()
    run(product, [sample["detail"], bad], 6)
    run(["product", "../wrong"], [], 2)
    run(["search", " "], [], 2)
    run(["search", "test", "--page", "2"], [], 2)
    run(search, [{"resources": {"results": {"products": []}}}], 2)
    run(search, [{}], 6)
    run(product, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(product, [sample["detail"], cli.nzfetch.FetchError("timeout")], 5)
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(search, [limited], 4)["error"]["retry_after"] == "20"
    for field, value in (("price", 9996), ("available", "false"), ("id", 22), ("title", None), ("option1", "9USW")):
        bad = deepcopy(sample["ajax"])
        bad["variants"][0][field] = value
        run(product, [sample["detail"], bad], 6)
    for field, value in (("price_currency", "AUD"), ("price", "99"), ("updated_at", "today")):
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"][0][field] = value
        run(product, [bad, sample["ajax"]], 6)
    sample["ajax"]["variants"].pop()
    run(product, [sample["detail"], sample["ajax"]], 6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["variants", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
