#!/usr/bin/env python3
"""Check the WEM trading day and error responses offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
HTML = (FIXTURES / "current.html").read_text()
START = datetime(2026, 12, 22, 8, tzinfo=cli.AWST)


def sample():
    data = json.loads((FIXTURES / "prices.json").read_text())
    rows = data["data"]["referenceTradingPrices"]
    # Preserve the three source observations and fill the gap with synthetic prices.
    rows[2:2] = [dict(tradingInterval=(START + timedelta(minutes=30*i)).isoformat(),
                      referenceTradingPrice=-1.05, isPublished=True) for i in range(2, 47)]
    return data


def run(code, *, html=HTML, data=None, error=None, hours=27, args=()):
    out = io.StringIO()
    with patch.object(cli, "now", return_value=START + timedelta(hours=hours)), \
            patch.object(cli.nzfetch, "fetch_text", return_value=html) as fetch, \
            patch.object(cli.nzfetch, "fetch_json", return_value=sample() if data is None else data,
                         side_effect=error) as download, redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert download.call_args.args[0] == cli.INDEX + "ReferenceTradingPrice_2026-12-22.json"
    return payload


def fixtures():
    payload = run(0)
    assert payload["meta"]["latest_data"] == "2026-12-23T07:30:00+08:00"
    assert payload["meta"]["complete"] and len(payload["results"]) == 48
    prices = [row["reference_trading_price_aud_per_mwh"] for row in payload["results"]]
    assert prices[:3] == [53.22, 52.50, -1.05] and prices[-1] == 49.0
    run(2, args=("--region", "WA"))
    for html in ("", HTML[:-12], HTML + HTML, '<a href="?page=2">' + HTML):
        run(6, html=html)
    run(6, hours=23)
    run(6, hours=48)
    run(6, data={})
    data = sample()
    data["data"]["referenceTradingPrices"].pop()
    run(6, data=data)
    for change in ({"tradingInterval": START.isoformat()}, {"isPublished": False},
                   {"referenceTradingPrice": None}, {"referenceTradingPrice": True},
                   {"referenceTradingPrice": float("nan")}):
        data = sample()
        data["data"]["referenceTradingPrices"][2].update(change)
        run(6, data=data)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture WEM trading day, price validation and unavailable files")
