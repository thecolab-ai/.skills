#!/usr/bin/env python3
"""Offline CLI contract and CKAN paging checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_json", **options) as fetch:
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.URL)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    page = check_fixtures()
    args = ["search", "rainfall"]
    second = invoke([*args, "--offset", "1", "--limit", "1"], page, 0)
    assert second["meta"]["source_url"].endswith("?q=rainfall&rows=1&start=1")
    last = invoke([*args, "--offset", "1576"], page, 0)
    assert last["meta"]["last_page"] and last["meta"]["next_offset"] is None
    assert not last["meta"]["complete"]
    invoke(args, page, 6)  # fewer than five packages despite the reported total
    invoke(args, {"success": False}, 6)
    invoke(args, {"success": True, "result": {"count": 0, "results": []}}, 2)
    invoke(["search", " "], None, 2)
    invoke([*args, "--offset", "-1"], None, 2)
    invoke([*args, "--limit", "11"], None, 2)
    page["result"]["count"] = 1
    assert invoke(args, page, 0)["meta"]["complete"]
    for field, value in [("private", True), ("name", "../admin"), ("num_resources", 9),
                         ("metadata_modified", "invalid"), ("organization", None)]:
        broken = deepcopy(page)
        broken["result"]["results"][0][field] = value
        invoke(args, broken, 6)
    page["result"]["count"] = 2
    page["result"]["results"] *= 2
    invoke(args, page, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["CKAN paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
