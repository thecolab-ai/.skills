#!/usr/bin/env python3
"""Offline checks for the BUSIT fare table, zones and failures."""
import io
import json
from contextlib import redirect_stdout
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
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    sample = PAGE[PAGE.index("<tr>\n<td>1"):PAGE.index("</tbody>")]
    rows = "".join(sample.replace("<td>1</td>", f"<td>{i}</td>") for i in range(2, 10))
    page = PAGE.replace("</tbody>", rows + "</tbody>")
    code, data = invoke(page)
    assert code == 0 and data["meta"]["total"] == len(data["results"]) == 10
    assert data["meta"]["effective_date"] is None and data["meta"]["currency"] == "NZD"
    assert "Three." in data["meta"]["transfer_rule"]
    central, = invoke(page, "--zones", "central")[1]["results"]
    assert central["cash"] == "$3.00" and central["under_5_or_supergold_concession"] == "FREE"
    one, = invoke(page, "--zones", "1")[1]["results"]
    assert one["bee_card"] == "$2.25" and one["community_connect"] == "$1.25"
    assert one["weekly_cap_youth_5_18"] == "$4.25" and one["weekly_cap_adult"] == "$6.25"
    assert one["weekly_cap_community_connect"] == "$5.25"
    assert invoke(page, "--zones", "Hamilton")[0] == 2
    for bad in ("", PAGE, page[:-10], page.replace("Cash", "Card"), page.replace('colspan="4"', 'colspan="2"'),
                page.replace("$4.25", "-"), page.replace("9</td>", "1</td>"),
                page.replace("<li>Two.</li>", ""), page.replace("Thames Connector", "Route"),
                page.replace("required", "needed"), page + '<a rel="next">Next</a>'):
        assert invoke(bad, "--zones", "central")[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
