#!/usr/bin/env python3
"""Offline command and source layout checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/alerts.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 23)


def invoke(response, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]), redirect_stdout(out):
        code = cli.main(["alerts", *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    result = cli.parse(PAGE, TODAY)
    assert result["meta"]["total_places"] == 3 and result["meta"]["latest_data"] == "2026-12-21"
    assert result["results"][0]["restrictions"] == ["✗ NO example A"]
    assert result["results"][1]["permitted_activities"] == ["✓ Example D"]
    assert "over seven days" in cli.parse(PAGE, date(2027, 1, 1))["meta"]["warning"]
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        code, data = invoke(PAGE, "--place", "one")
        assert code == 0 and data["results"][0]["places"] == ["Ōne"]
        assert data["meta"]["returned_places"] == 1
        assert invoke(PAGE, "--place", "Missing")[0] == 2
        for bad in ("", PAGE[:-10], PAGE.replace("Three", "Two"), PAGE.replace("2026", "2027"),
                    PAGE.replace("Second</span>", "Wrong</span>"), PAGE.replace("✓", "✗"),
                    PAGE.replace("<li>Three</li>", ""), PAGE.replace("Restrictions", "Conditions"),
                    PAGE.replace("Last updated", "Next update"), PAGE.replace("Level 1", "Level 5")):
            assert invoke(bad)[0] == 6
    assert invoke(PAGE, "--bad")[0] == 2
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
