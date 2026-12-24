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
    assert invoke(args=["--stop", "example"])["results"][0]["id"] == "sample-1"
    assert invoke(args=["--stop", "999999"])["meta"]["returned"] == 1
    for term in ("", "no such place", "123", ".*"):
        invoke(2, ["--stop", term])
    empty = {"data": {"widgets": {"infraAlerts": []}}}
    assert "unknown" in invoke(5, payload=empty)["error"]["message"]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[empty, SAMPLE]) as fetch:
        assert cli.run(["--stop", "Example"])["results"][0]["id"] == "sample-1"
        assert fetch.call_count == 2
    for payload in (None, {}, {"data": None}, {**SAMPLE, "errors": [{}]},
                    {"data": {"widgets": {"infraAlerts": "blocked"}}}):
        invoke(6, payload=payload)
    for field, value in (("stops", []), ("type", "other"), ("subtitle", "�"),
                         ("content", "<del>old</del>"), ("url", "https://invalid.example"),
                         ("timestamps", {"lastModification":"2026-06-01T01:00:00"}),
                         ("timestamps", {"lastModification":"2099-06-01T01:00:00Z"})):
        sample = deepcopy(SAMPLE)
        sample["data"]["widgets"]["infraAlerts"][0][field] = value
        doc = cli.parse(sample, None, {}, NOW)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["returned"] == 1 and "sample-1" in doc["meta"]["skipped"][0]
    assert cli.timestamp("2026-06-01T04:30:00+10:30") == cli.timestamp("2026-05-31T18:00:00Z")
    assert cli.timestamp("2026-06-01T04:30:00-03:30") == cli.timestamp("2026-06-01T08:00:00Z")
    for field in ("from", "to", "lastModification"):
        for offset in ("+00:60", "-00:60", "+24:00", "-23:99", "+00:00:60"):
            broken = deepcopy(SAMPLE)
            times = broken["data"]["widgets"]["infraAlerts"][0]["timestamps"]
            target = times if field == "lastModification" else times["validity"][0]
            target[field] = target[field][:-1] + offset
            doc = invoke(payload=broken)
            assert [r["id"] for r in doc["results"]] == ["sample-2"], (field, offset)
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
            assert "sample-1" in doc["meta"]["skipped"][0]
            invoke(6, ["--stop", "Example"], broken)
    for value in ("", "  ", None, "�"):
        broken = deepcopy(SAMPLE)
        broken["data"]["widgets"]["infraAlerts"][0]["announcementType"] = value
        doc = invoke(6, ["--stop", "Example"], broken)
        assert doc["meta"]["partial"] and "sample-1" in doc["meta"]["skipped"][0]
    for index in (0, 2):
        conflict = deepcopy(SAMPLE)
        rows = conflict["data"]["widgets"]["infraAlerts"]
        rows.insert(index, dict(rows[0], subtitle="Changed access notice"))
        doc = invoke(payload=conflict)
        assert [x["id"] for x in doc["results"]] == ["sample-2"]
        assert doc["meta"]["skipped_count"] == 2 and doc["meta"]["partial"]
        invoke(6, ["--stop", "123456"], conflict)
    damaged = deepcopy(SAMPLE)
    damaged["data"]["widgets"]["infraAlerts"][0]["content"] = "<del>old</del>"
    for term in ("Example", "123456"):
        args = ["--stop", term]
        doc = invoke(6, args, damaged)
        assert doc["meta"]["partial"] and "sample-1" in doc["meta"]["skipped"][0]
        assert "unknown" in doc["error"]["message"]
        err = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", return_value=damaged), redirect_stderr(err):
            assert cli.main(args) == 6
        assert "sample-1" in err.getvalue() and "Partial" in err.getvalue()
    sample = deepcopy(SAMPLE)
    rows = sample["data"]["widgets"]["infraAlerts"]
    rows.extend([None, {}, rows[0], {"announcementType": "other"}])
    m = cli.parse(sample, None, {}, NOW)["meta"]
    assert m["returned"] == 2 and m["partial"] and m["skipped_count"] == 3 and m["other_types"] == 1
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
