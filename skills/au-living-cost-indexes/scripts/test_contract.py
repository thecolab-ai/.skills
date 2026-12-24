#!/usr/bin/env python3
"""Offline CLI contract and ABS living cost checks."""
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
    args = ["--group", "employee"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-09" and not result["meta"]["release_due"]
    assert result["results"][0]["annual_change"] == "5.1" and result["meta"]["returned"] == 1
    assert invoke([], page, 0)["meta"]["total"] == 5
    past = invoke(["--group", "age-pensioner", "--quarter", "2026-06"], page, 0)
    assert past["results"][0]["quarterly_change"] == "0.5" and past["results"][0]["annual_change"] == "4.7"
    assert invoke(args, page.replace("3/02/2027", "22/12/2026"), 0)["meta"]["release_due"]
    invoke(["--group", "retired"], None, 2)
    invoke(["--quarter", "2026-07"], None, 2)
    invoke(["--quarter", "2016-09"], page, 2)
    for broken in ("", page + page, page.split("Jun-26")[0], page.replace("Employee LCI (%)", "CPI (%)"),
                   page.replace("Annual change (%)", "Quarterly change (%)"), page.replace(">5.1<", ">n.p.<"),
                   page.replace(">5.1<", ">5.2<", 1), page.replace("Jun-26", "Mar-26"),
                   page.replace("September 2026", "June 2026"), page.replace("4/11/2026", "4/11/2027"),
                   page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-living-cost-indexes", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
