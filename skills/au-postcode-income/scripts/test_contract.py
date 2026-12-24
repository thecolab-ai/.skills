#!/usr/bin/env python3
"""Offline CLI contract and source checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures, workbook


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": (source, "", cli.URL)}
    with patch.object(cli.nzfetch, "fetch_bytes", **options) as fetch:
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


@patch.object(cli, "COUNT", 3)
def check():
    raw = check_fixtures()
    args = ["0800", "--year", "2023-24"]
    result = invoke(args, raw, 0)
    assert result["meta"]["returned"] == 1 and result["meta"]["total"] == 12
    assert result["results"][0]["average_aud"] == 74573
    assert invoke(["2600"], raw, 0)["results"][0]["median_aud"] == 42327
    assert invoke(["6872"], raw, 0)["results"][0]["source_marker"] == "na"
    for bad in (["800"], ["08XX"], ["0800", "--year", "2024-25"], ["0800", "--page", "2"]):
        invoke(bad, None, 2)
    invoke(["0000"], raw, 2)
    for broken in (b"", raw[:-50], workbook('r="AH2"', 'r="ZZ2"'), workbook("63390", "na"),
                   workbook("5907", "0"), workbook('r="AL4"', 'r="AK4"'), workbook(">800<", ">2600<")):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-postcode-income", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
