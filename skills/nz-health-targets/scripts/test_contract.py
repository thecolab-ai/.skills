#!/usr/bin/env python3
"""Offline checks for Health NZ results and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture, pack


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=(pack(body) if body else b"bad", "", cli.URL), side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0)
    assert result["meta"]["paging_complete"] and result["meta"]["listed"] == 150
    assert len(result["results"]) == 6 and result["results"][-1]["provisional"]
    row, = invoke(0, ["--level", "district", "--area", "Zone 1", "--target", "ed"])["results"]
    assert row["area"] == "Zone 1" and row["result"] == "71.3%"
    for old, new in (("Result", "Volume"), ("2026/27", "2024/25"), ("71.3%", "107.1%"),
                     ("Q1 26/27", "Q1 25/26"), ("Zone 19", "Zone 18"), ("71.3%", "withheld"),
                     ("seven calendar", "eight calendar"), ("<w:body>", "")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    invoke(2, ["--target", "unknown"])
    invoke(2, ["--level", "district", "--area", "Zone"])
    invoke(2, ["--level", "region", "--area", "missing"])
    invoke(2, ["--page", "2"])
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
