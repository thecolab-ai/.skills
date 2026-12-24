#!/usr/bin/env python3
"""Check plan fields and unavailable states without network access."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 3 and meta["latest_data"] is None
    wireless, dsl, fibre = data["results"]
    assert wireless["monthly_ex_gst"] == "45" and wireless["monthly_inc_gst"] == "51.75"
    assert wireless["data"] == "40GB Data Cap" and "4G" in wireless["speed"]
    assert "Huawei B818 or TP-Link Deco X58" in wireless["conditions"][-1]
    assert "one-off cost of $250 ($287.50 incl GST)" in wireless["conditions"][-2]
    assert all("B818" not in str(row) for row in (dsl, fibre))
    assert "BYO Modem or Router" in dsl["other_terms"] and len(dsl["conditions"]) == 1
    assert fibre["monthly_inc_gst"] == "69.00" and "Tuatahi" in fibre["conditions"][1]
    assert "$46.00 inc GST" in fibre["conditions"][0] and "20Mb upload" in fibre["speed"]
    for row in (wireless, dsl, fibre):
        assert run("--service", row["service"])["results"] == [row]
    run("--service", "business", code=2)
    run("--page", "2", code=2)
    damaged = PAGE.replace("69.00 incl GST", "")
    kept = run("--service", "dsl", page=damaged)
    assert kept["results"] == [dsl] and kept["meta"]["partial"]
    assert kept["meta"]["skipped"] == [fibre["plan"]] and kept["meta"]["skipped_count"] == 1
    assert kept["meta"]["total"] == 3 and kept["meta"]["returned"] == 1
    assert run(page=damaged)["results"] == [wireless, dsl]
    run("--service", "fibre", page=damaged, code=6)
    for bad in (PAGE.replace("#4g-modem-info", "#other"), PAGE.replace("40GB", ""),
                PAGE.replace("4G Capable Modem", "Other")):
        assert run(page=bad)["results"] == [dsl, fibre]
        run("--service", "4g", page=bad, code=6)
    for bad in (PAGE.replace("Residential Only", "Business Only"), PAGE.replace("20Mb upload", "")):
        assert run(page=bad)["results"] == [wireless, dsl]
    for bad in (PAGE.replace('id="4g-modem-info"', ""), PAGE.replace("one-off cost", "monthly cost"),
                PAGE.replace("compatible 4G router", "router"), PAGE.replace("$287.50", ""),
                "", PAGE[:-10], PAGE.replace("incl GST", "ex GST"), PAGE.replace("No fixed", "Fixed"),
                PAGE.replace("Sign Up", ""), PAGE.replace("one-off installation", "monthly fee"),
                PAGE.replace("res-fibre-terms-info", "other", 1), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
