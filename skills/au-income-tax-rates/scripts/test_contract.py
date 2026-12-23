#!/usr/bin/env python3
"""Offline CLI contract and ATO table checks."""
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
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    pages = check_fixtures()
    page = pages["resident"]
    args = ["rates", "resident", "2026-27"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-08-13"
    assert "Medicare levy surcharge" in result["meta"]["applicability"]
    assert result["results"][1]["tax_on_this_income"] == "15c for each $1 over $18,200"
    assert invoke(["rates", "foreign", "2026–27"], pages["foreign"], 0)["meta"]["total"] == 3
    invoke(["rates", "working-holiday", "2026-27"], pages["working-holiday"], 2)
    invoke(["rates", "unknown", "2026-27"], None, 2)
    invoke(["rates", "resident", "2026-28"], None, 2)
    for broken in ("", "<html>denied</html>", page.replace("Taxable income", "Gross income"),
                   page.replace("$18,201", "$18,202"), page.replace("over $18,200", "over $18,000"),
                   page.replace("August 2026", "August 2030"), page.replace("full year", "part year"),
                   page.replace("and over", ""), page.split("</table>")[0], page + page):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["ATO tables", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
