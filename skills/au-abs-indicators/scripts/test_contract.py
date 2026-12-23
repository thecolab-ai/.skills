#!/usr/bin/env python3
"""Offline CLI contract and corrupt ABS table checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.URL)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    page = check_fixtures()
    args = ["indicators", "--match"]
    result = invoke([*args, "CPI"], page, 0)
    row, = result["results"]
    assert result["meta"]["latest_data"] == row["period"] == "October 2026"
    assert row["value"] == "104.91" and row["change_same_period_last_year"] == "4.9"
    assert row["release_url"].endswith("/consumer-price-index-australia/oct-2026")
    row, = invoke([*args, "unemployment"], page, 0)["results"]
    assert row["change_previous_period"] == "0.0 pts" and row["unit"] == "%"
    assert invoke([*args, "Lending indicators"], page, 0)["meta"]["total"] == 6
    invoke([*args, "unknown indicator"], page, 2)
    invoke([*args, " "], None, 2)
    for broken in ("", "<html>denied</html>", page[:-10], page.replace("Period", "Year"),
                   page.replace("104.91", ""), page.replace("October 2026", "October 2030"),
                   page.replace("2026", "2024"), page.replace("/statistics/", "//other/"),
                   page + page):
        invoke(["indicators"], broken, 6)
    invoke(["indicators"], cli.nzfetch.Blocked("blocked"), 4)
    invoke(["indicators"], cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(["indicators"], limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["ABS snapshot", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
