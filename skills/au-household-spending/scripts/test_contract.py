#!/usr/bin/env python3
"""Offline CLI contract and ABS spending checks."""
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
    args = ["--state", "nt"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-10" and result["meta"]["previous_month"] == "2026-09"
    assert result["meta"]["total"] == 9 and result["meta"]["returned"] == 1
    assert result["results"][0]["monthly_change_pct"]["Total"] == "1.0"
    assert invoke(["--state", "au"], page, 0)["results"][0]["monthly_change_pct"]["Total"] == "0.1"
    assert invoke([], page.replace("12/01/2027", "23/12/2026"), 0)["meta"]["release_due"]
    for invalid in ("", "TAS.", "Sydney"):
        invoke(["--state", invalid], None, 2)
    for broken in ("", page + page, page.replace("Vic.", "Tas."),
                   page.replace("10.7", "-"), page.replace(">0.1<", ">0.2<", 1),
                   page.replace(">-0.6</td></tr></tbody></table>", ">0.6</td></tr></tbody></table>", 1),
                   page.replace(">0.0<", "><"), page.replace("30/11/2026", "25/12/2026"),
                   page.replace("Oct-2026", "Oct-2024"), page.replace("Food", "Rent"),
                   page.replace("current price", "volume"), page.split("</table>")[0],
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
        report["checks"].extend(["au-household-spending", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
