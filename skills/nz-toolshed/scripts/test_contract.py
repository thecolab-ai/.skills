#!/usr/bin/env python3
"""Deterministic schedule and filter checks."""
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
    item = run(["branch B", "--year", "2099"], 0)
    assert item["meta"]["total"] == 3 and item["meta"]["returned"] == 1
    assert item["results"][0]["closed_in_red"] == ["Branch B"]
    for args in (["missing"], [" "], ["--year", "2098"], ["--page", "2"]):
        run(args, 2)
    for old, new in (("#ff0000", "blue"), ("<td>", "<th>"), ("</html>", ""), ("</tr>", ""),
                     ("2099", "2000"), ("10.00am - 4.00pm", ""), ("1st January", "32nd January"),
                     ("marked in red are CLOSED", "marked in red are OPEN")):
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
        report["checks"].extend(["schedule", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
