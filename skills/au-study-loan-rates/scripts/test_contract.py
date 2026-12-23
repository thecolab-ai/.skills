#!/usr/bin/env python3
"""Offline CLI contract and ATO loan checks."""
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
    page, rates = pages["repayment"], pages["indexation"]
    args = ["repayment", "2026-27"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-06-30"
    assert result["results"][2]["repayment"] == "$9,028 plus 17c for each $1 over $129,717"
    assert invoke(["repayment", "2024–25"], page, 0)["meta"]["total"] == 19
    assert invoke(["indexation", "2024"], rates, 0)["results"][0]["indexation_rate"] == "4% (previously 4.7%)"
    invoke(["repayment", "2026-28"], None, 2)
    invoke(["repayment", "2018-19"], page, 2)
    invoke(["indexation", "2026-27"], None, 2)
    invoke(["indexation", "2028"], rates, 2)
    invoke(["unknown", "2020"], None, 2)
    for broken in ("", page + page, page.replace("Repayment income", "Taxable income"),
                   page.replace("$69,529", "$69,530"), page.replace("over $69,528", "over $69,527"),
                   page.replace("June 2026", "June 2030"), page.replace("your total", "some"),
                   page.replace("AASL", "XXX"), page.split("</table>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    for broken in (rates.replace("2.8%", "np"), rates.replace("2024", "2023"), rates.replace("11", "12"),
                   rates.replace("Indexation rate table", "Other"), rates.replace("1&nbsp;June", "1 July")):
        invoke(["indexation", "2026"], broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["ATO study loans", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
