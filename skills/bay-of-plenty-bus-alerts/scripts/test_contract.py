#!/usr/bin/env python3
"""Offline Baybus fixture and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
FEED = SAMPLE["feed"]
ROUTES = SAMPLE["routes"]
STAMP = FEED["header"]["timestamp"]


def invoke(*args, feed=FEED, routes=ROUTES):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[feed, routes]), redirect_stdout(out), \
            patch.object(cli.time, "time", return_value=STAMP):
        code = cli.main(["alerts", *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] in (cli.FEED, cli.ROUTES)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke("--route", "1")
    assert code == 0 and data["meta"]["matches"] == 2
    assert len(data["meta"]["matched_routes"]) == 2
    assert data["meta"]["latest_data"] == "2026-12-23T23:14:58+13:00"
    assert [w["phase"] for w in data["results"][0]["periods"]] == ["ended", "active"]
    assert data["results"][0]["informed_entity"][0]["trip"]["trip_id"] == "100"
    assert invoke("--route-id", "2401")[1]["results"][0]["id"] == "102"
    assert invoke("--period", "upcoming")[1]["results"][0]["informed_entity"][0]["stop_id"] == "123"
    assert invoke("--period", "active")[1]["meta"]["matches"] == 1
    assert invoke("--route", "8")[1]["meta"]["matches"] == 0
    assert invoke("--route", "99")[0] == invoke("--period", "last")[0] == 2
    assert "over 15 minutes" in cli.parse(FEED, ROUTES, STAMP + 901)["meta"]["warnings"][0]
    assert cli.local(1782864000).endswith("+12:00")
    ended = deepcopy(FEED)
    ended["entity"][0]["alert"]["active_period"][1].update(start=STAMP - 100, end=STAMP)
    assert invoke(feed=ended)[1]["meta"]["matches"] == 1
    assert invoke("--period", "all", feed=ended)[1]["meta"]["matches"] == 2
    assert invoke(routes=ROUTES[:1])[0] == 6
    assert invoke(routes=[{"wrong_column": "A"}])[0] == 6
    for bad in (dict(FEED, entity=[]), dict(FEED, next="page2"), dict(FEED, entity=FEED["entity"] * 2),
                dict(FEED, header={"timestamp": STAMP, "incrementality": 1}),
                dict(FEED, header={"timestamp": STAMP + 3600, "incrementality": 0})):
        assert invoke(feed=bad)[0] == 6
    assert invoke(feed=cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(routes=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(feed=cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
