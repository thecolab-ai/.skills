#!/usr/bin/env python3
"""Offline CLI contract and source checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch:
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
    page = check_fixtures()
    args = ["2000"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2021"
    assert result["results"][0]["median_mortgage_repayments_aud_per_month"] == 2800
    invoke(["0800"], page, 6)
    for code in ("800", "10000", "2A00", "../1"):
        invoke([code], None, 2)
    for broken in ("", page + page, page.replace("2021", "2016"), page.replace("POA2000", "SAL2000"),
                   page.replace("Median age", "Mean age"), page.replace("$625", "np"),
                   page.replace("50.9%", "101%"), page.replace("exclude", "include"), page.replace("27,936", ""),
                   page.replace("$2,225", "2225"), page.split("</table>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    invoke(["0000"], missing, 2)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-census-postcodes", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
