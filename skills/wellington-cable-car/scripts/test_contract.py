#!/usr/bin/env python3
"""Offline Cable Car parser and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    group = invoke(SAMPLE, 0, "fares", "--group", "family")
    assert group["meta"]["currency"] == "NZD" and group["meta"]["returned"] == 2
    assert group["results"][0]["passenger"] == "1 adult & children"
    hours = invoke(SAMPLE, 0, "hours")
    assert hours["meta"]["source_date"] is None and hours["meta"]["paging_complete"]
    invoke(SAMPLE, 2, "fares", "--group", "senior")
    for bad in ("", SAMPLE[:-12], SAMPLE.replace("From $1", ""), SAMPLE.replace("On-peak", "Off-peak"),
                SAMPLE.replace("Family (Return)", "Return"), SAMPLE.replace("NZ SuperGold", "Other"),
                SAMPLE.replace("</body>", '<a rel="next">Next</a></body>'),
                SAMPLE.replace("/sites/", "https://example.invalid/"), SAMPLE.replace("<td>Adult", "<td></td><td>Adult")):
        invoke(bad, 6, "fares")
    for bad in (SAMPLE.replace("Friday", "Thursday"), SAMPLE.replace("7:00am", "17:00am"),
                SAMPLE.replace("navbar-top", "old"), SAMPLE.replace("Schedule", "Seasonal")):
        invoke(bad, 6, "hours")
    invoke(cli.nzfetch.Blocked("403"), 4, "hours")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "fares")
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4, "fares")
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
