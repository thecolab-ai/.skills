#!/usr/bin/env python3
"""Offline schedule, paging and error checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(pages, code, *args, now=datetime(2026, 12, 24)):
    out = io.StringIO()
    with patch.object(cli, "SIZE", 1), patch.object(cli.nzfetch, "fetch_json", side_effect=pages) as fetch, \
            redirect_stdout(out), patch.object(cli.nztime, "now", return_value=now):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    for i, call in enumerate(fetch.call_args_list):
        assert json.loads(call.kwargs["data"])["CurrentPage"] == i
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke([], 2, "unknown")
    invoke([SAMPLE], 2, "in-port", "--vessel", "unknown")
    invoke([], 2, "arriving", "--vessel", " ")
    invoke([{}], 6, "arriving")
    empty = invoke([dict(SAMPLE, totalCount=0, vessels=SAMPLE["vessels"][:0])], 0, "in-port")
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert "No vessels listed" in empty["meta"]["warning"]
    invoke([dict(totalCount=0, vessels=[], error="Service unavailable")], 6, "in-port")
    first = dict(SAMPLE, totalCount=2)
    second = deepcopy(first)
    second["vessels"][0]["vesselName"] = "Example Two"
    data = invoke([first, second], 0, "arriving", "--vessel", "TWO")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["meta"]["pages"] == 2 and data["meta"]["paging_complete"]
    assert data["results"][0]["arrival_estimated"] and data["results"][0]["overdue_estimate"]
    invoke([first, first], 6, "in-port")
    invoke([first, SAMPLE], 6, "in-port")
    invoke([first, dict(totalCount=2, vessels=[])], 6, "in-port")
    invoke([SAMPLE], 6, "departed")
    assert "older" in invoke([SAMPLE], 0, "departed", now=datetime(2027, 2, 1))["meta"]["warning"]
    row = invoke([SAMPLE], 0, "departed", now=datetime(2026, 12, 25))["results"][0]
    assert not row["departure_estimated"]
    bad = deepcopy(SAMPLE)
    bad["vessels"][0]["arrivalDate"]["minute"] = 31
    invoke([bad], 6, "in-port")
    invoke([cli.nzfetch.Blocked("403")], 4, "in-port")
    invoke([first, cli.nzfetch.FetchError("timeout")], 5, "in-port")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke([limited], 4, "in-port")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
