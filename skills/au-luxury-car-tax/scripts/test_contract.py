#!/usr/bin/env python3
"""Offline CLI contract and ATO LCT checks."""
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
    options = {"side_effect": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"] in (cli.URL, cli.DEFINITIONS)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            assert fetch.call_count == len(source)
        return result


def check():
    rates, definitions = check_fixtures()
    args = ["2026-27"]
    result = invoke(args, [rates, definitions], 0)
    assert result["meta"]["latest_data"] == "2026-06-01" and result["meta"]["total"] == 15
    assert result["meta"]["definitions"]["latest_data"] == "2025-04-01"
    assert result["results"][0]["fuel_efficient_threshold_aud"] == "$91,661"
    assert invoke(["2012–13"], [rates, definitions], 0)["results"][0]["other_vehicle_threshold_aud"] == "$59,133"
    invoke(["2025-27"], None, 2)
    invoke(["2027-28"], [rates], 2)
    for broken in ("", rates + rates, rates.split("2012&ndash;13")[0], rates.replace("Other vehicles", "Others"),
                   rates.replace("33%", "np"), rates.replace("$91,661", "0"), rates.replace("2026-27", "2024-25"),
                   rates.replace("June 2026", "June 2030"), rates + '<a rel="next">Next</a>'):
        invoke(args, [broken], 6)
    for broken in ("", definitions.replace("2025", "2024"), definitions.replace("and</strong>", "or</strong>"),
                   definitions.replace("3.5", ""), definitions.replace("7&nbsp;", ""),
                   definitions.replace("does not exceed", "exceeds"), definitions.replace("doesn't exceed", "exceeds"),
                   definitions.replace("100&nbsp;kilometres", "100&nbsp;miles"), definitions.replace("other than", ""),
                   definitions.replace("9-5(1)", ""), definitions.split("<ul>")[0], definitions + definitions):
        invoke(args, [rates, broken], 6)
    invoke(args, [cli.nzfetch.Blocked("blocked")], 4)
    invoke(args, [rates, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, [rates, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-luxury-car-tax", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
