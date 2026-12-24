#!/usr/bin/env python3
"""Check BNZ cards without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/comparison.html").read_text(encoding="utf-8").replace(
    "TERMS", "This rate is variable. Account fees are subject to change. "
    "pay the full current balance shown on each statement by the due date to take advantage "
    "of the interest-free days on purchases. Total maximum ATM cash advance value, in a 24 hour period")
def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["total"] == 2 and meta["paging_complete"] and meta["latest_data"] is None
    lite, platinum = data["results"]
    assert lite["purchase_percent_pa"] == "8.80" and lite["account_fee_half_yearly_nzd"] == "0"
    assert platinum["cash_advance_percent_pa"] == "12.50" and platinum["minimum_credit_limit_nzd"] == "2500"
    assert platinum["minimum_monthly_repayment"] == "3% or $50 (whichever is more)"
    assert lite["atm_cash_advance_limit_24h_nzd"] == "1200" and lite["interest_free_days_up_to"] == 50
    assert lite["additional_card_half_yearly_nzd"] == "2.50"
    invoke("--card", "unknown", expected=2)
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">', PAGE.replace("BNZ Lite", "Other", 1),
                 PAGE.replace("2,500", "2,50"), PAGE.replace("8.80%", ""),
                 PAGE.replace("half-yearly", "yearly"), PAGE.replace("more", "less"),
                 PAGE.replace("per annum", "per month"), PAGE.replace("24 hour", "48 hour"),
                 PAGE.replace("Cash advance", "Account fee"), PAGE.replace("<td>$450</td>", "")):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
