#!/usr/bin/env python3
"""Offline fare, cash exception, completeness and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/fares.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


@patch.object(cli, "ZONES", ["1"])
@patch.object(cli, "EXAMPLE_COUNT", 2)
def check_fixture():
    code, data = invoke(PAGE, "--zones", "1")
    assert code == 0 and data["meta"]["effective_date"] is None and data["meta"]["total"] == 3
    standard, cash, regular = data["results"]
    assert standard["adult_cash"] == regular["adult_cash"] == "$4.00" and not regular["cash_only"]
    assert cash["cash_only"] and cash["community_connect_cash"] == "$1.00" and "adult_bee_card" not in cash
    assert invoke(PAGE, "--example", "patea")[1]["results"] == [cash]
    for args in (("--example", " "), ("--example", "absent"), ("--zones", "5")):
        assert invoke(PAGE, *args)[0] == 2
    for old in ("</html>", "Youth 5-18", "$1.50", "Bookings are required", "Cash only", "103", "Pātea",
                'colspan="2"', "SuperGold</h4>", "</accordion-item>", "Zones Travelled", "</td>"):
        assert invoke(PAGE.replace(old, "", 1))[0] == 6, old
    for bad in ("", PAGE + '<a rel="next">Next</a>', PAGE + "<a class='next' href='/2'>&rarr;</a>", PAGE.replace("$4.00", "$4.50", 1)):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
