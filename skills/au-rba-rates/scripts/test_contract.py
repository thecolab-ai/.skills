#!/usr/bin/env python3
"""Offline CLI contract and corrupt RBA file checks."""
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
    cash, fx = check_fixtures()
    distinct = cash.replace("4.85,4.85", "4.85,4.84")
    row, = invoke(["cash"], distinct, 0)["results"]
    assert row["cash_rate_target"] == "4.85" and row["interbank_overnight_cash_rate"] == "4.84"
    assert invoke(["fx", "jpy"], fx, 0)["results"][0]["indicative_rate"] == "104.86"
    invoke(["cash", "--date", "2026-12-23"], cash, 2)
    invoke(["fx", "XYZ"], None, 2)
    invoke(["fx", "USD"], None, 2)
    invoke(["cash", "--date", "2026-02-29"], None, 2)
    for broken in ("", "<html>denied</html>", fx.replace("FXRNZD", "other"),
                   fx.replace("Units,JPY,NZD", "Units,JPY,USD"),
                   fx.replace("RBA,RBA", "RBA,Other"), fx.replace("1.2096", ""),
                   fx.replace("1.2096", "NaN"), fx.rsplit("23-Dec", 1)[0],
                   fx.replace("2026", "2025"), fx.replace("2026", "2027")):
        invoke(["fx", "NZD"], broken, 6)
    invoke(["cash"], cash.replace("4.85,4.85", "4.85,"), 6)
    invoke(["cash"], cli.nzfetch.Blocked("blocked"), 4)
    invoke(["cash"], cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(["cash"], limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["F1", "F11.1", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
