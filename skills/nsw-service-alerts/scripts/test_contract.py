#!/usr/bin/env python3
"""Offline validity, stop, filter and source failure checks."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixture


def invoke(code=0, args=(), payload=SAMPLE, error=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=payload, side_effect=error), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.PAGE and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(args=["--text", "example"])["results"][0]["id"] == "sample-1"
    assert invoke(args=["--route", "x10"])["meta"]["returned"] == 1
    assert invoke(args=["--route", "X1", "--text", "closure"])["meta"]["returned"] == 1
    invoke(2, ["--route", "X"])
    invoke(2, ["--route", "X10", "--text", "closure"])
    for term in ("", "no such place", "123", ".*"):
        invoke(2, ["--text", term])
    invoke(2, payload={"data": {"widgets": {"alertsByMode": []}}})
    for payload in (None, {}, {"data": None}, {**SAMPLE, "errors": [{}]},
                    {"data": {"widgets": {"alertsByMode": "blocked"}}}):
        invoke(6, payload=payload)
    for field, value in (("lines", None), ("type", "other"), ("subtitle", "�"),
                         ("content", "<del>old</del>"), ("url", "https://invalid.example"),
                         ("timestamps", {"lastModification":"2026-06-01T01:00:00"}),
                         ("timestamps", {"lastModification":"2099-06-01T01:00:00Z"})):
        sample = deepcopy(SAMPLE)
        sample["data"]["widgets"]["alertsByMode"][0][field] = value
        doc = cli.parse(sample, None, None, {}, NOW)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["returned"] == 1 and "sample-1" in doc["meta"]["skipped"][0]
    damaged = deepcopy(SAMPLE)
    damaged["data"]["widgets"]["alertsByMode"][0]["content"] = "<del>old</del>"
    for term in ("Example", "closure"):
        args = ["--text", term]
        doc = invoke(6, args, damaged)
        assert doc["meta"]["partial"] and "sample-1" in doc["meta"]["skipped"][0]
        assert "unknown" in doc["error"]["message"]
        err = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", return_value=damaged), redirect_stderr(err):
            assert cli.main(args) == 6
        assert "sample-1" in err.getvalue() and "Partial" in err.getvalue()
    sample = deepcopy(SAMPLE)
    rows = sample["data"]["widgets"]["alertsByMode"]
    rows.extend([None, {}, rows[0]])
    m = cli.parse(sample, None, None, {}, NOW)["meta"]
    assert m["returned"] == 2 and m["partial"] and m["skipped_count"] == 3 and m["infrastructure_count"] == 1
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
