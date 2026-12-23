#!/usr/bin/env python3
"""Offline CLI contract and ABS loan size checks."""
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
    args = ["owner", "--state", "nsw"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-09" and not result["meta"]["release_due"]
    assert result["results"][0]["average"] == "847.0" and result["meta"]["returned"] == 1
    assert invoke(["owner"], page, 0)["meta"]["total"] == 9
    nt = invoke(["investor", "--state", "NT", "--quarter", "2026-06"], page, 0)
    assert nt["results"][0]["average"] == "443.0" and nt["meta"]["unit"] == "thousand AUD"
    assert invoke(args, page.replace("10/02/2027", "22/12/2026"), 0)["meta"]["release_due"]
    invoke(["owner", "--state", "XYZ"], None, 2)
    invoke(["owner", "--quarter", "2026-07"], None, 2)
    invoke(["investor", "--quarter", "2016-09"], page, 2)
    invoke(["tenant"], None, 2)
    for broken in ("", page + page, page.split("847.0")[0], page.replace("NSW", "SA"),
                   page.replace("&#039;000", "$b"), page.replace("847.0", "n.p."),
                   page.replace("Jun-26", "Mar-26"), page.replace("September Quarter", "June Quarter"),
                   page.replace("11/11/2026", "11/11/2027"), page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-home-loan-sizes", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
