#!/usr/bin/env python3
"""Offline CLI contract and RBA yield checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, now=datetime(2026, 12, 23)):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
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
    daily, monthly = check_fixtures()
    args = ["daily"]
    result = invoke(args, daily, 0)
    assert result["meta"]["publication_date"] == "2026-12-18"
    assert result["meta"]["latest_row_age_days"] == 7 and not result["meta"]["partial"]
    # The next Friday falls on Christmas Day, followed by another holiday on Monday.
    holiday = invoke(args, daily, 0, datetime(2026, 12, 29))
    assert holiday["meta"]["latest_data"] == "2026-12-16"
    assert holiday["meta"]["latest_row_age_days"] == 13
    invoke(args, daily, 0, datetime(2027, 1, 5))
    assert "out of date" in invoke(args, daily, 0, datetime(2027, 1, 6))["meta"]["warning"]
    assert result["results"][2]["yield_percent_pa"] == "4.340"
    assert invoke(["daily", "2021-08-23"], daily, 0)["meta"]["available"] == 4
    old = invoke(["daily", "2013-05-20"], daily, 0)
    assert old["meta"]["partial"] and old["meta"]["available"] == 1
    assert old["results"][3]["yield_percent_pa"] == "3.229"
    assert old["results"][4]["yield_percent_pa"] is None
    past = invoke(["monthly", "2026-10"], monthly, 0)
    assert past["meta"]["period"] == "2026-10" and past["meta"]["latest_data"] == "2026-11"
    assert past["results"][-1]["yield_percent_pa"] == "2.907"
    invoke(["weekly"], None, 2)
    invoke(["monthly", "2026-13"], None, 2)
    invoke(["daily", "2026-11"], None, 2)
    invoke(["daily", "2021-08-02"], daily, 2)
    invoke(["daily", "2026-12-20"], daily, 2)
    # A date with nothing after it at the end of the file could be a cut-short reply.
    invoke(args, daily.replace("16-Dec-2026,4.465,4.326,4.340,4.668,2.541", "16-Dec-2026"), 6)
    for broken in ("", daily + daily, monthly, daily.split("14-Dec-2026")[0],
                   daily.replace("FCMYGBAG2D", "FCMYGBAG3D"), daily.replace("4.465", "np"),
                   daily.replace("16-Dec-2026", "15-Dec-2026"), daily.rstrip()[:-2],
                   daily.replace("18-Dec-2026", "18-Nov-2026"), daily.replace("18-Dec-2026", "28-Dec-2026"),
                   daily.replace("18-Dec-2026", "19-Dec-2026", 1), daily + "Next page"):
        invoke(args, broken, 6)
    invoke(["monthly"], monthly.replace("30-Nov", "20-Nov"), 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-bond-yields", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
