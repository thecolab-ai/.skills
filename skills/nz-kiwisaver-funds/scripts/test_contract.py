#!/usr/bin/env python3
"""Offline Smart Investor page and CLI tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = json.loads((FIX / "source-sample.json").read_text())
FUND = (FIX / "fund.html").read_text(encoding="utf-8")
FUND_ID = "SCH1/OFR2/FND3"


def invoke(*args, expected=0, page=PAGE, fund=FUND, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=page, side_effect=failure), \
            patch.object(cli.nzfetch, "fetch_text", return_value=fund, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.SOURCE_URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    search = ("search", "Example")
    data = invoke(*search)
    assert data["meta"]["next_page"] == 2 and data["results"][0]["id"] == FUND_ID
    card, = PAGE["results"]
    assert data["results"][0]["category"] == "Balanced"
    uncategorised = card.replace('<div class="tag"><span class="sr-only">Tag -</span>Balanced</div>', '')
    mixed = dict(PAGE, results_per_page=2, has_more=False, next_page=None,
                 results=[uncategorised, card.replace("FND3", "FND4")])
    rows = invoke(*search, page=mixed)["results"]
    assert [r["category"] for r in rows] == [None, "Balanced"]
    wrong = uncategorised.replace("KiwiSaver", "Managed Fund")
    invoke(*search, page=dict(PAGE, results=[wrong]), expected=6)
    partial = invoke(*search, page=dict(mixed, results=[wrong, mixed["results"][1]]))
    assert partial["meta"]["partial"] and partial["meta"]["skipped"] == 1
    assert partial["meta"]["skipped_cards"] == [{"position": 1, "id": FUND_ID, "reason": "Missing or unexpected KiwiSaver tags"}]
    assert partial["meta"]["returned"] == 1 and not partial["meta"]["all_matches_returned"]
    unique = card.replace("FND3", "FND4")
    for repeated in (card, uncategorised, wrong):
        duplicate = dict(PAGE, results_per_page=3, total=4, results=[card, unique, repeated])
        result = invoke(*search, page=duplicate)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped"] == 2 and meta["returned"] == 1
        assert meta["total"] == 4 and meta["next_page"] == 2 and not meta["all_matches_returned"]
        assert result["results"][0]["id"].endswith("FND4")
        assert [(s["position"], s["id"]) for s in meta["skipped_cards"]] == [(1, FUND_ID), (3, FUND_ID)]
    invoke(*search, page=dict(mixed, results=[card, card]), expected=6)
    second = dict(PAGE, current_page=2, has_more=False, previous_page=1, next_page=None)
    meta = invoke(*search, "--page", "2", page=second)["meta"]
    assert meta["last_page"] and not meta["all_matches_returned"] and "page=2" in meta["source_url"]
    for page in [None, dict(PAGE, results=[]), second, dict(PAGE, next_page=3),
                 dict(PAGE, results=["bad"]), dict(PAGE, total=True)]:
        invoke(*search, page=page, expected=6)
    blank = dict(PAGE, total=0, results=[], next_page=None, has_more=False)
    empty = invoke(*search, page=blank)
    for key in ("error", "errors"):
        invoke(*search, page=dict(blank, **{key: "Search failed"}), expected=6)
    invoke(*search, page={k: v for k, v in blank.items() if k != "previous_page"}, expected=6)
    assert empty["results"] == [] and empty["meta"]["all_matches_returned"]
    invoke(*search, "--page", "0", expected=2)
    invoke("fund", "../wrong", expected=2)
    data = invoke("fund", FUND_ID)
    assert data["meta"]["latest_data"] == "2026-09-30"
    row, = data["results"]
    assert row["annual_fee_nzd_on_40000"] == "200.00" and row["risk_indicator_out_of_7"] == 3
    field = "five_year_average_annual_return_after_fees_and_28pct_pir"
    assert row[field] == "-1.02%"
    absent = FUND.replace("Five-year returns -1.02%", "No five-year returns data is available")
    assert invoke("fund", FUND_ID, fund=absent)["results"][0][field] is None
    undated = absent.replace('<div class="tag">Balanced</div>', '').replace("30 September 2026", "")
    detail = invoke("fund", FUND_ID, fund=undated)
    row, = detail["results"]
    assert row[field] is None and row["category"] is None and row["returns_period_end"] is None
    assert "latest_data" not in detail["meta"] and row["annual_fee_nzd_on_40000"] == "200.00"
    invoke("fund", FUND_ID, fund=FUND.replace("30 September 2026", ""), expected=6)
    for old in ("FND3", "KiwiSaver", "0.50%", "28% PIR", "$40,000", "Total combined fees",
                "-1.02%", "</html>", "3 out of 7"):
        invoke("fund", FUND_ID, fund=FUND.replace(old, "", 1), expected=6)
    assert "185 days" in invoke("fund", FUND_ID, fund=FUND.replace("2026", "2024"))["meta"]["warning"]
    invoke(*search, failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("fund", FUND_ID, failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(*search, failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
