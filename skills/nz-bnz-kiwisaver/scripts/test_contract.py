#!/usr/bin/env python3
"""Offline tests using trimmed BNZ table rows and synthetic page text."""
import contextlib
from datetime import date
import html
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]


def fixture(command, mutate=None):
    key = cli.IDS[command]
    rows = json.loads((SKILL / "tests/fixtures" / (key + ".json")).read_text())
    if mutate:
        mutate(rows)
    text = ("The buy and sell unit prices shown below are for 18 December 2026" if command == "prices"
            else "BNZ KiwiSaver Scheme Fund performance to 30 November 2026. "
                 "Test after deducting Management Fees but before deducting tax.")
    data = html.escape(json.dumps({"table": rows, "bodyTextTop": text}))
    return (f'<div id="{key}" data-component="RichTextTable" data-parameters="{data}"></div>'
            '<li><p>The inception date of the funds, test.</p></li></html>')


def run(args, page, code=0):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page,
                      side_effect=page if isinstance(page, Exception) else None) as fetch, \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock, contextlib.redirect_stdout(out):
        clock.now.return_value = cli.datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        assert fetch.call_count == (0 if code == 2 else 1)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    prices = fixture("prices")
    returns = fixture("returns")
    result = run(["prices", "--fund", "default"], prices)
    assert result["meta"]["total_funds"] == 8 and result["meta"]["latest_data"] == "2026-12-18"
    assert result["results"] == [{"fund": "Default Fund", "buy_nzd": "1.3060", "sell_nzd": "1.3046"}]
    result = run(["returns"], returns)
    funds = {r["fund"]: r["returns"] for r in result["results"]}
    assert result["meta"]["latest_data"] == "2026-11-30"
    assert funds["Default Fund"]["5 years (per annum)"] == "n/a"
    assert funds["Balanced Fund"]["1 month"] == "-0.27%"
    assert "stale" in cli.parse(prices, "prices", date(2027, 2, 1))[1]
    run(["prices", "--fund", "growths"], None, 2)
    for bad in ("", prices[:-8], prices.replace("2026", "2027"), prices.replace("Buy", "Sell"),
                prices.replace("1.3060", "n/a"), prices + '<a rel="next">', fixture("prices", lambda r: r.pop())):
        run(["prices"], bad, 6)
    for bad in (returns.replace("before", "after"), returns.replace("inception date", "start"),
                returns.replace("1 month", "2 months"), fixture("returns", lambda r: r[1].pop())):
        run(["returns"], bad, 6)
    run(["prices"], cli.nzfetch.FetchError("timeout"), 5)
    run(["returns"], cli.nzfetch.Blocked("challenge"), 4)
    limited = run(["prices"], cli.nzfetch.RateLimited("429", retry_after="15"), 4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(SKILL)
    check_fixtures()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
