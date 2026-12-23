#!/usr/bin/env python3
"""Offline patronage contract."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import sample, fixtures


def invoke(code, *args, data=None, failure=None):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=data or sample(), side_effect=failure), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert invoke(0)["meta"]["latest_data"] == "2024-12"
    assert "Stale" in invoke(0, "--all")["meta"]["warnings"][0]
    assert invoke(0, "--month", "2024-11")["results"][0]["boardings"]["Regional bus"] is None
    invoke(2, "--month", "2024-13")
    invoke(2, "--month", "2017-12")
    for total in (0, 4):
        data = sample()
        data["result"]["total"] = total
        if not total:
            data["result"]["records"] = []
        invoke(6, data=data)
    data = sample()
    del data["result"]["records"][1]["Metropolitan tram"]
    invoke(6, data=data)
    data = sample()
    data["result"]["records"].pop(1)
    data["result"]["total"] = 2
    invoke(6, data=data)
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    assert invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]["retry_after"] == "45"
    print(json.dumps(audit))
