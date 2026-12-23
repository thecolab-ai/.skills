#!/usr/bin/env python3
"""Offline Watercare CLI and chart checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, fixture, page


def check(source, expected, *args, now=NOW):
    kwargs = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **kwargs) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        if expected == 2:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return data


def checks():
    good = fixture()
    check(None, 2, "--dam", "Huia")
    check(None, 2, "--dam", " ")
    result = check(good, 0, "--dam", "Waitākere")
    assert result["results"] == [{"dam": "Waitakere", "full_percent": 75.5}]
    assert result["meta"]["latest_data"] == "2026-12-23T11:00:00"
    assert result["meta"]["total"] == 1 and result["meta"]["dams_in_system"] == 10
    assert "hours old" in check(good, 0, now=NOW + timedelta(hours=4))["meta"]["warning"]
    check(good, 6, now=NOW + timedelta(days=2))
    check(good, 6, now=NOW - timedelta(hours=2))
    for bad in ("", good[:-10], good + good, good.replace("volumePercentage", "level"),
                good.replace("Upper Huia", "Lower Huia"), good.replace("75.5", "101"),
                good.replace("75.5", "null"), good.replace("80.5", "82.5", 1)):
        check(bad, 6)
    partial = json.loads(SAMPLE.read_text())
    partial["currentDamLevels"].pop()
    check(page(partial), 6, "--dam", "Waitakere")
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["chart", "age", "filter", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
