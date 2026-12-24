#!/usr/bin/env python3
"""Offline CLI contract and ATO FBT checks."""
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
    args = ["2027"]
    data = invoke(args, page, 0)
    assert data["meta"]["latest_data"] == "2026-05-20" and data["meta"]["total"] == 5
    assert data["results"] == [dict(fbt_year_ending="2027-03-31", fbt_percent="47", type_1_factor="2.0802",
                                    type_2_factor="1.8868", reportable_taxable_value_exceeds_aud="2000",
                                    minimum_grossed_up_aud="3773", record_keeping_exemption_aud="10962",
                                    car_parking_threshold_aud="11.48", benchmark_interest_percent="8.27")]
    assert invoke(["2023"], page, 0)["results"][0]["benchmark_interest_percent"] == "4.52"
    assert cli.parse_page(page, "2027", datetime(2027, 4, 1).date())[1]["warning"]
    invoke(["2026-27"], None, 2)
    invoke(["2022"], page, 2)
    invoke(["2028"], page, 2)
    for broken in ("", page + page, page.split("4.52%")[0], page.replace("Exceeds", "At least"),
                   page.replace("11.48", "1148"), page.replace("lower gross-up", "higher gross-up"),
                   page.replace("47%", "45%", 1), page.replace("8.62%", "8.62"),
                   page.replace("2.0802", "1.8868"), page.replace("Interest rate", "Threshold"),
                   page.replace("2024", "2023"), page.replace("20 May 2026", "20 May 2027"),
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
        report["checks"].extend(["au-fbt-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
