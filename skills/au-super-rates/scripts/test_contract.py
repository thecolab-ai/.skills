#!/usr/bin/env python3
"""Offline CLI contract and ATO super checks."""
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
    page, caps = pages["guarantee"], pages["caps"]
    args = ["guarantee", "2026-27"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-04-17"
    assert result["results"][0]["earnings_basis"] == "qualifying earnings"
    assert invoke(["caps", "2025–26"], caps, 0)["results"][0]["general_non_concessional_cap_aud"] == "$120,000"
    invoke(["caps", "2016-17"], None, 2)
    invoke(["guarantee", "2020-21"], None, 2)
    invoke(["guarantee", "2026-28"], None, 2)
    invoke(["guarantee", "2027-28"], page, 2)
    invoke(["unknown", "2026-27"], None, 2)
    for broken in ("", page + page, page.replace("annual", "quarterly"), page.replace("Norfolk", "Christmas"),
                   page.replace("$270,830", "n/a"), page.replace("12.00", "12%"), page.replace("April 2026", "April 2030"),
                   page.replace("qualifying earnings", "taxable earnings"), page.split("</table>")[0],
                   page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    for broken in (caps.replace("All ages", "Under 45"), caps.replace("Note&nbsp;1", "Note&nbsp;3"),
                   caps.replace("is nil", "is higher"), caps.replace("$32,500", "-"), caps.replace("Amount of cap", "Tax")):
        invoke(["caps", "2026-27"], broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-super-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
