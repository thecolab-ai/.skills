#!/usr/bin/env python3
"""Deterministic directory and filter checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(args, code, page=SAMPLE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    item = run(["tamaki", "--service", "pickup"], 0)
    assert item["meta"]["total"] == 2 and item["meta"]["returned"] == 1
    assert item["meta"]["updated_at"] is None
    assert run(["0002"], 0)["results"][0]["notices"] == ["Relocation"]
    assert run(["--service", "drop-off"], 0)["meta"]["returned"] == 1
    for args in (["0002", "--service", "pickup"], ["missing"], [" "],
                 ["--page", "2"], ["--service", "delivery"]):
        run(args, 2)
    for old, new in (("strong>2", "strong>3"), ("card-title", "unknown"), ("</html>", ""),
                     ('class="text"', 'class="other"'), ("another-op-shop", "sample-op-shop")):
        run([], 6, SAMPLE.replace(old, new))
    run([], 6, "")
    run([], 5, cli.nzfetch.FetchError("timeout"))
    run([], 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run([], 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["directory", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
