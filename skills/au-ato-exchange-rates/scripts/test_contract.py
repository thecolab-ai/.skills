#!/usr/bin/env python3
"""Offline CLI contract and ATO monthly currency checks."""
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
    page = check_fixtures()
    args = ["2026-11", "nzd"]
    result = invoke(args, page, 0)
    assert result["meta"]["month"] == "2026-11" and result["meta"]["total"] == 19
    assert result["results"][0]["quotes"] == 21
    assert invoke(["2026-09", "JPY"], page, 0)["results"][0]["average_per_aud"] == "111.4450"
    assert invoke(args, page.replace("1.2261", "1.22612"), 0)["results"][0]["average_per_aud"] == "1.22612"
    for invalid in ("2025-06", "2026-12", "2028-07", "2026-15", "26-11", ""):
        invoke([invalid, "NZD"], None, 2)
    invoke(["2026-10", "ZZZ"], None, 2)
    for old, new in (("A$1", "USD"), ("quotes", "average"), ("New Zealand", "Australia"),
                     ("1.2261", "0.0000"), (">21<", ">32<"), ("n/a", "0.1234"), ("</table>", ""),
                     ("15 December", "25 December"), ("October, November", "May, November"),
                     ("rates to November", "rates to December"), ("Canadian dollar", "")):
        assert old in page
        invoke(args, page.replace(old, new, 1), 6)
    for broken in ("", page + page, page.split("</tr>")[0],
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
        report["checks"].extend(["au-ato-exchange-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
