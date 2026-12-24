#!/usr/bin/env python3
"""Offline CLI contract and ABS State Accounts checks."""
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
    assert result["meta"]["latest_data"] == "2025-26" and result["meta"]["next_release"] is None
    assert result["meta"]["chain_volume_reference"] == "2024-25" and not result["meta"]["possibly_stale"]
    assert result["results"] == [dict(state="NT", area="Northern Territory", gsp_volume_percent="3.2",
                                      gsp_per_capita_volume_percent="1.6", real_gross_state_income_percent="-2.3",
                                      gsp_current_price_percent="5.2")]
    assert invoke([], page, 0)["results"][1]["gsp_per_capita_volume_percent"] == "0.0"
    assert invoke(["--state", "AU"], page, 0)["results"][0]["gsp_current_price_percent"] == "5.4"
    scheduled = page.replace("Next release</span> Unknown", "Next Release 22/12/2026")
    assert invoke(args, scheduled, 0)["meta"]["possibly_stale"]
    assert cli.parse_page(page, datetime(2027, 11, 19).date())[1]["possibly_stale"]
    invoke(["--state", "NZ"], None, 2)
    invoke(["--state", ""], None, 2)
    for broken in ("", page + page, page.split("Current price")[0], page.replace("NSW", "ACT"),
                   page.replace("2025-26", "2024-25", 1), page.replace("2024-25", "2023-24"),
                   page.replace("0.0", "na"), page.replace("5.1", ""), page.replace("% change", "$m"),
                   page.replace("ABS projections.", ""), page.replace("Current price values", "Volume"),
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
        report["checks"].extend(["au-state-accounts", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
