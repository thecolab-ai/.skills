#!/usr/bin/env python3
"""Offline CLI contract and APRA list checks."""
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
    args = ["list", "--name", "UP bank"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-12-21"
    assert result["meta"]["listed"] == 6 and result["meta"]["returned"] == 1
    assert result["meta"]["complete_page"] and not result["meta"]["older_than_90_days"]
    assert result["results"] == [{"adi_entry": "Bendigo and Adelaide Bank Limited",
                                   "listed_under_entry": ["Adelaide Bank", "Bendigo Bank", "Rural Bank", "Up Bank"]}]
    assert invoke(["list", "--name", "Qudos"], page, 0)["results"][0]["adi_entry"].startswith("Bank Australia")
    assert len(invoke(["list"], page, 0)["results"]) == 6
    assert invoke(args, page.replace("2026", "2024"), 0)["meta"]["older_than_90_days"]
    invoke(["list", "--name", "***"], None, 2)
    invoke(["list", "--name", "Imaginary"], page, 2)
    for broken in ("", "<html>denied</html>", page.replace("ADIs", "products"), page + page,
                   page.replace("December 2026", "December 2030"), page.split("Rural Bank")[0],
                   page.replace("ME Bank", ""), page.replace("</li>", "</td>"), page.replace("Up Bank", "<b>A</b>"),
                   page.replace("</div>", "<ul></ul></div>"), page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["APRA names", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
