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
    search = ["search", "shell"]
    product = ["product", "sample-shell"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    result = run(product, [sample["detail"], sample["page"]], 0)
    assert result["meta"]["latest_data"] == "2025-12-23T21:31:15+11:00"
    assert result["meta"]["total"] == 2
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
    for before, after in (("80.0", "89.0"), ("InStock", ""), ("?variant=23", "?variant=22"),
                          ("TEST/L", "BAD"), ("AUD", "NZD"), ("</script>", "")):
        run(product, [sample["detail"], sample["page"].replace(before, after)], 6)
    for field, value in (("price_currency", "NZD"), ("price", "99"), ("updated_at", "today")):
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"][0][field] = value
        run(product, [bad, sample["page"]], 6)
    future = deepcopy(sample["detail"])
    future["product"]["updated_at"] = "2099-12-23T21:31:15+11:00"
    run(product, [future], 6)
    sample["detail"]["product"]["variants"].pop()
    run(product, [sample["detail"], sample["page"]], 6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["variants", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
