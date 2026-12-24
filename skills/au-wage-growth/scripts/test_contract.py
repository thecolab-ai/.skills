#!/usr/bin/env python3
"""Offline CLI contract and ABS earnings checks."""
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
    args = ["industry", "--match", "MINING"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-09" and not result["meta"]["release_due"]
    assert result["results"] == [dict(industry="Mining", quarterly_percent="1.4", annual_percent="4.2",
                                      basis="Original")]
    assert invoke(["state", "--match", "Vic"], page, 0)["results"][0]["annual_percent"] == "3.3"
    assert invoke(["industry", "--match", "trade"], page, 0)["meta"]["returned"] == 2
    sectors = invoke(["sector", "--match", "public"], page, 0)
    assert sectors["meta"]["total"] == 9 and sectors["meta"]["returned"] == 3
    assert [r["quarterly_percent"] for r in sectors["results"]] == ["1.0", "1.3", "1.5"]
    assert [r["basis"] for r in sectors["results"]] == ["Trend", "Seasonally adjusted", "Original"]
    assert invoke(args, page.replace("23/02/2027", "22/12/2026"), 0)["meta"]["release_due"]
    invoke(["state", "--match", "XYZ"], None, 2)
    invoke(["industry", "--match", "  "], None, 2)
    invoke(["industry", "--match", "XYZ"], page, 2)
    invoke(["sector", "--match", "XYZ"], page, 2)
    invoke(["occupation"], None, 2)
    for broken in ("", page + page, page.split("All industries")[0], page.replace("Mining", "Other"),
                   page.replace("Annual change (%)", "Quarterly change (%)"), page.replace("4.2", "n.p."),
                   page.replace("3.5", "3.2", 2), page.replace("September 2026", "June 2026"),
                   page.replace('rowspan="3"', 'rowspan="2"'), page.replace("Index series is original", "Adjusted"),
                   page.replace("18/11/2026", "18/11/2027"), page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-wage-growth", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
