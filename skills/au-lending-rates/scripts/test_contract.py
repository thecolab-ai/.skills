#!/usr/bin/env python3
"""Offline CLI contract and RBA lending checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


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
    page = check_fixture()
    args = ["housing"]
    result = invoke(args, page, 0)
    assert result["meta"]["older_than_60_days"] and result["meta"]["returned"] == 6
    assert result["meta"]["total"] == 9 and result["meta"]["complete_page"]
    assert invoke(["business"], page, 0)["results"][0]["purpose"] == "Small business"
    assert len(invoke(["all"], page, 0)["results"]) == 9
    invoke(["cash"], None, 2)
    swapped = page.replace("Outstanding loans", "X").replace("New loans", "Outstanding loans").replace("X", "New loans")
    for broken in ("", page + page, swapped, page.split("</table>")[0],
                   page.replace("October 2026", "December 2026"), page.replace("% per annum", "points"),
                   page.replace("Investment", "Owner-occupier"), page.replace("1.11", "na"),
                   page.replace("Table F6", "Table F7"), page.replace("variable and fixed", "fixed"),
                   page.replace("Interest-only", "Principal-and-interest"), page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["RBA rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
