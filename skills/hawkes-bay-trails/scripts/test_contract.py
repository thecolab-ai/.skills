#!/usr/bin/env python3
"""Offline checks for the trail news layout, searches and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/trails.html").read_text(encoding="utf-8")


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
    code, data = invoke(PAGE, "--search", "one")
    assert code == 0 and data["meta"]["total_articles"] == 2 and data["meta"]["returned"] == 1
    row, = data["results"]
    assert row["message"] == "Closure & detour Until May 2027" and row["date_in_title"] == "15/7/26"
    assert row["article_url"].endswith("#article11") and row["has_inline_image"]
    assert invoke(PAGE, "--search", "second")[1]["results"][0]["date_in_title"] is None
    assert invoke(PAGE, "--search", "Unrelated")[0] == 2
    assert invoke(PAGE, "--search", " ")[0] == 2
    for bad in ("", PAGE[:-10], PAGE.replace('class="article"', 'class="story"', 1),
                PAGE.replace("article11", "article21"), PAGE.replace("article4-12", "article4-11"),
                PAGE.replace("Second notice", ""), PAGE.replace("Read more", "Next page")):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
