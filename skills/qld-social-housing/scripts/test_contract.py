#!/usr/bin/env python3
"""Test the aggregate register contract without fetching household data."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures, responses


def invoke(code, sample=SAMPLE, args=(), today=datetime(2026, 12, 23), failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=failure or responses(sample)):
        clock.now.return_value = today
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    empty = deepcopy(SAMPLE)
    empty["count"]["total"] = 0
    empty["query"]["records"].clear()
    result = invoke(0, empty)
    assert result["results"] == [] and "No applications listed" in result["meta"]["note"]
    faulty = [json.dumps(dict(json.loads(r), error="x")) for r in responses(empty)]
    assert invoke(6, failure=faulty)["results"] == []
    data = invoke(0)
    assert data["meta"]["paging_complete"] and data["meta"]["matched_applications"] == 7744
    assert data["meta"]["matched_people_on_applications"] == 11843
    assert all(r["area"] == "Queensland" for r in data["results"])
    for bad in (" ", "Unlisted"):
        invoke(2, args=["--council", bad])
    for key, field, value in [("count", "total_was_estimated", True), ("count", "total", 75),
                              ("package", "num_resources", 5), ("package", "resources", []),
                              ("query", "records_truncated", True), ("query", "records", []),
                              ("query", "records", SAMPLE["query"]["records"] * 2), ("query", "sql", "changed")]:
        bad = deepcopy(SAMPLE)
        bad[key][field] = value
        invoke(6, bad)
    for field in ("ApplicationListStatusDesc", "ApplicationListCategory", "LocalGovtAuthority",
                  "RehousingListDesc", "people", "smallest", "populated"):
        bad = deepcopy(SAMPLE)
        bad["query"]["records"][0][field] = None
        invoke(6, bad)
    assert "185 days old" in invoke(0, today=datetime(2027, 5, 1))["meta"]["note"]
    invoke(6, today=datetime(2026, 9, 29))
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    with patch.object(cli.time, "sleep") as pause:
        assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
        assert not cli.plain(" ’ ")
        status = main()
        pause.assert_any_call(10)
    raise SystemExit(status)
