#!/usr/bin/env python3
"""Offline checks for the Napier cruise layout, dates and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/cruise.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke(PAGE, "--vessel", "sea", "--date", "2099-01-01")
    assert code == 0 and data["meta"]["total"] == 1 and data["meta"]["page_updated"] is None
    row, = data["results"]
    assert row["disembarkation_eta"] == "2099-01-01T08:30" and row["etd"] == "2099-01-01T16:30"
    assert row["vessel"] == "Test & Sea" and row["to"] == "To be notified"
    assert row["passengers"] == 123 and row["crew"] is None and row["berth"] == "4"
    assert invoke(PAGE, "--vessel", "ghost")[0] == 2
    assert invoke(PAGE, "--vessel", " ")[0] == 2
    assert invoke(PAGE, "--date", "2099-01-02")[0] == 2
    assert invoke(PAGE, "--date", "2099-02-29")[0] == 2
    for bad in ("", PAGE[:-10], PAGE.replace("2099", "2009"), PAGE.replace("8:30", "17:00"),
                PAGE.replace("row-1", "row-2"), PAGE.replace("Thu 01-Jan |", "Wed 31-Dec |"),
                PAGE.replace("PASS", "PAX"), PAGE.replace("cell-11", "cell-12"),
                PAGE.replace("123", "n/a"), PAGE.replace("not-data", "next"),
                PAGE + '<a rel="next">Next page</a>'):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
