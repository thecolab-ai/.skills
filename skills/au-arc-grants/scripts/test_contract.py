#!/usr/bin/env python3
"""Test two trimmed ARC response shapes with substitute data."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "tests/fixtures/example.json").read_text())
SEARCH = json.loads((ROOT / "tests/fixtures/search.json").read_text())


def invoke(code, *args, report=REPORT, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=report, side_effect=failure), redirect_stdout(out):
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    row, = invoke(0, "--code", "xx01/01234")["results"]
    assert row["announced_aud"] == 12000 and row["current_aud"] is None
    assert row["current_organisation"] is None and row["project_start"] is None
    assert row["url"].endswith("XX01%2F01234")
    data = invoke(0, "--search", "rail", "--page", "2", report=SEARCH)
    assert data["meta"]["total"] == 21 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] is None and data["meta"]["next_page"] is None
    assert data["results"][0]["announced_aud"] == 11000 and "current_aud" not in data["results"][0]
    changed = deepcopy(REPORT)
    changed["data"]["attributes"].update({"funding-current": 0, "project-start-date": "2002-03-01"})
    row, = invoke(0, "--code", "XX01/01234", report=changed)["results"]
    assert row["current_aud"] == 0 and row["project_start"] == "2002-03-01"


def errors():
    invoke(2, "--code", "../bad")
    invoke(2, "--search", " ")
    invoke(2, "--search", "rail", "--page", "0")
    invoke(6, "--code", "XY123")
    for field in ("funding-current", "funding-at-announcement", "scheme-name", "grant-status"):
        bad = deepcopy(REPORT)
        del bad["data"]["attributes"][field]
        invoke(6, "--code", "XX01/01234", report=bad)
    for key, value in (("total-size", 22), ("actual-page-size", 0), ("requested-page-number", 1),
                       ("search-description", None)):
        bad = deepcopy(SEARCH)
        bad["meta"][key] = value
        invoke(6, "--search", "rail", "--page", "2", report=bad)
    invoke(6, "--search", "other", "--page", "2", report=SEARCH)
    bad = deepcopy(SEARCH)
    bad["data"] = []
    bad["meta"].update({"total-size": 0, "total-pages": 0, "actual-page-size": 0, "requested-page-number": 1})
    empty = invoke(0, "--search", "rail", report=bad)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    invoke(6, "--search", "rail", report=dict(bad, errors=[{"title": "Search unavailable"}]))
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "No matching grants listed")
    invoke(4, "--code", "XX01", failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, "--code", "XX01", failure=cli.nzfetch.FetchError("timeout"))
    # Only a 404 for a project code says that it was not found, and not after a request to slow down.
    for expected, args, status, wait in ((2, ("--code", "XX01"), 404, None), (5, ("--code", "XX01"), 404, "5"),
                                         (2, ("--search", "rail"), 400, None), (5, ("--search", "rail"), 404, None)):
        refused = cli.nzfetch.FetchError(f"HTTP {status}")
        refused.status, refused.retry_after = status, wait
        invoke(expected, *args, failure=refused)
    limited = invoke(4, "--code", "XX01", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
