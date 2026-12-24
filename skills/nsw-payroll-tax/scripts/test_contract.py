#!/usr/bin/env python3
"""Offline CLI contract and NSW payroll checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, year=2026):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(year, 12, 23)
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
    args = ["monthly"]
    data = invoke(args, page, 0)
    assert data["meta"]["total"] == 3 and data["meta"]["latest_data"] == "2026-07-01"
    assert [r["days"] for r in data["results"]] == [28, 30, 31]
    assert invoke(["annual"], page, 0)["meta"]["returned"] == 2
    annual = invoke(["2025-26"], page, 0)
    assert annual["meta"]["returned"] == 1 and annual["meta"]["total"] == 2
    assert annual["results"][0]["tax_rate_percent"] == "4.21"
    invoke(["2001-02"], page, 2)
    invoke(["weekly"], None, 2)
    invoke(args, page, 6, 2027)
    leap = page.replace("2027", "2028").replace("2026", "2027").replace("2025", "2026")
    leap = leap.replace("2027-27", "2027-28")
    invoke(args, leap, 6, 2027)
    assert invoke(args, leap.replace("> 28 <", "> 29 <"), 0, 2027)["results"][0]["days"] == 29
    for broken in ("", page + page, page.replace("Tax rate", "Wages"), page.replace("4.21%", "n.p."),
                   page.replace("2026-27", "2025-26"), page.replace("2025", "2024"),
                   page.replace("$142,055", "$153,100"), page.replace("$151,918", ""),
                   page.split("31 </td>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["nsw-payroll-tax", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
