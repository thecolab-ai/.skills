#!/usr/bin/env python3
"""Offline CLI contract and RBA deposit checks."""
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
    args = ["households"]
    result = invoke(args, page, 0)
    assert result["meta"]["publication_date"] == "2026-12-07"
    assert result["meta"]["total"] == 12 and result["meta"]["months"] == 3
    assert [r["rate_percent_pa"] for r in result["results"]] == ["1.1", "1.4", "1.7", "2.0"]
    past = invoke(["institutions", "--month", "2026-09"], page, 0)
    assert past["meta"]["latest_data"] == "2026-10"
    assert past["results"][-1]["month"] == "2026-09" and past["results"][-1]["series_id"] == "PDRNTI"
    invoke(["banks"], None, 2)
    invoke(["total", "--month", "2026-13"], None, 2)
    invoke(["total", "--month", "2026-07"], page, 2)
    for broken in ("", page + page, page.split("31-Oct-2026")[0], page.replace("PDROH", "PDROI"),
                   page.replace("At-call", "Term"), page.replace("1.2", "np"), page.rstrip()[:-2],
                   page.replace("Monthly", "Weekly"), page.replace("07-Dec-2026", "07-Sep-2026"),
                   page.replace("07-Dec-2026", "07-Jan-2027"), page.replace("30-Sep-2026", "31-Aug-2026"),
                   page.replace("07-Dec-2026", "08-Dec-2026", 1), page + "Next page"):
        invoke(args, broken, 6)
    assert "out of date" in invoke(args, page, 0, datetime(2027, 2, 1))["meta"]["scope"]
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-deposit-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
