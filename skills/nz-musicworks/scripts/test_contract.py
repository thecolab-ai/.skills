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
    item = run(["tamaki"], 0)
    assert item["meta"]["total"] == 1 and item["meta"]["time_zone"] == "Pacific/Auckland"
    assert item["results"][0]["last_updated"] == "2025-11-30 14:58:17"
    assert run([], 0, SAMPLE.replace("2099", "2001"))["results"][0]["special_hours"] == []
    for args in (["missing"], [" "], ["--page", "2"]):
        run(args, 2)
    for old, new in (("visible", "hidden"), ("Sunday", "Friday"), ("</html>", ""), ("2025", "2098"),
                     ("specialhours", "other"), ("2099-12-26", "2099-13-26"), ("openhours", "old"),
                     ("sample-music", "//other"), ("];",""), ('"close":"4:00PM"', '"close":null')):
        run([], 6, SAMPLE.replace(old, new))
    run([], 6, "")
    run([], 6, "window.stores = [];</html>")
    run([], 4, "<title>Client Challenge</title>")
    run([], 5, cli.nzfetch.FetchError("timeout"))
    run([], 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run([], 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["directory", "weekly and special hours", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
