#!/usr/bin/env python3
"""Offline CLI contract and ATO excise checks."""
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
    args = ["2026-08-03", "--tariff", "1.11"]
    result = invoke(args, page, 0)
    assert result["meta"]["open_ended"] and result["meta"]["returned"] == 2
    assert "over 48 litres" in result["results"][0]["description"]
    assert "8–48 litres" in result["results"][1]["description"]
    assert invoke(["2026-02-02"], page, 0)["results"][0]["rate"] == "54.74"
    before = invoke(["2026-08-02", "--tariff", "2"], page, 0)
    assert not before["meta"]["open_ended"] and before["results"][0]["rate"] == "107.99"
    assert invoke(["2026-08-03", "--tariff", "2"], page, 0)["results"][0]["rate"] == "110.15"
    assert invoke(["2026-09-10", "--tariff", "3.5"], page, 0)["results"][0]["rate"] == "Free"
    invoke(["2026-02-01"], page, 2)
    for invalid in ("2026-12-24", "2026-02-30", "20261010", ""):
        invoke([invalid], None, 2)
    invoke(["2026-08-03", "--tariff", "1.3"], None, 2)
    for key, replacement in (("litre", "kg"), ("1.15%", "2%"), ("55.83", ""), ("10.57", "10.59"),
                             ("1.11", "1.1"), ("Free", "0"), ("Description", "Rate"),
                             ("3&nbsp;August", "4&nbsp;August"), ("8 December", "28 December"),
                             ("less than", ""), ("</table>", "")):
        assert key in page
        invoke(args, page.replace(key, replacement, 1), 6)
    for broken in ("", page + page, page.replace("2026", "2025"), page.split("</tr>")[0],
                   page.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-alcohol-excise", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
