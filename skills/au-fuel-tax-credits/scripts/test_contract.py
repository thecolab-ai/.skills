#!/usr/bin/env python3
"""Offline CLI contract and ATO fuel checks."""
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
    old, page = pages[2025], pages[2026]
    args = ["2026-08-03", "--fuel", "liquid"]
    result = invoke(args, page, 0)
    assert result["meta"]["effective_to"] is None and result["meta"]["warning"]
    assert result["results"][0]["other_business"] == "53.7" and result["meta"]["returned"] == 1
    assert invoke(["2026-08-03", "--fuel", "gas"], page, 0)["results"][0]["heavy_public_roads"] == "0"
    gas = invoke(["2026-08-02", "--fuel", "gas"], page, 0)
    assert gas["meta"]["effective_to"] == "2026-08-02" and "3" in gas["meta"]["notes"]
    assert gas["results"][0]["heavy_public_roads"] == "3.2" and gas["results"][0]["unit"].endswith("kilogram")
    assert invoke(["2026-03-31"], old, 0)["meta"]["notes"].keys() == {"1", "2", "3", "4"}
    assert invoke(["2026-06-30", "--fuel", "e85"], old, 0)["results"][0]["other_business"] == "8.870"
    for bad in (["2026-02-29"], ["2027-01-01"], ["2025-06-30"], ["2026-07-01", "--fuel", "unknown"]):
        invoke(bad, None, 2)
    for broken in ("", page + page, page[:-12], old, page.replace("Eligible fuel type", "Product"),
                   page.replace("kilogram", "litre"), page.replace("3 August 2026", "4 August 2026"),
                   page.replace("21.3", "-"), page.replace("B100", "B10"), page.replace("Note&nbsp;4", ""),
                   page.replace("29 July 2026", "29 July 2027"), '<a rel="next">' + page):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-fuel-tax-credits", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
