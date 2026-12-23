#!/usr/bin/env python3
"""Offline CLI contract and ABS labour force checks."""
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
    args = ["adjusted", "--state", "tas"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-11"
    assert result["meta"]["total"] == 7 and result["meta"]["returned"] == 1
    assert result["results"][0]["unemployment_rate_monthly_change"] == "0.4 pts"
    assert invoke(["trend", "--state", "NT"], page, 0)["results"][0]["unemployment_rate"] == "5.0%"
    assert invoke(["trend", "--state", "AU"], page, 0)["results"][0]["employed_people"] == 14763100
    due = invoke(["trend"], page.replace("21/01/2027", "23/12/2026"), 0)
    assert due["meta"]["release_due"] and due["meta"]["total"] == 9
    for code in ("ACT", "nt", "ZZ"):
        invoke(["adjusted", "--state", code], None, 2)
    invoke(["original"], None, 2)
    for broken in ("", page + page, page.replace("Victoria", "Tasmania"),
                   page.replace("279,500", "-"), page.replace("0.4 pts", "0.4%"), page.replace("5.8%", ""),
                   page.replace("not available", "available"), page.replace("17/12/2026", "25/12/2026"),
                   page.replace("November 2026", "October 2026", 1), page.replace("Employed people", "Persons"),
                   page.split("</table>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-labour-force", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
