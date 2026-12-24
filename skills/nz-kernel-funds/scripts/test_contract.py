#!/usr/bin/env python3
"""Offline fund table and CLI checks."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/funds.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page,
                      side_effect=page if isinstance(page, Exception) else None):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-10-31" and meta["partial"] and meta["total"] == 2
    first, second = data["results"]
    assert first["name"] == "Sample & Co" and first["inception"] == "2018-06-13"
    assert first["three_months_pct"] == "-0.44" and first["five_years_pa_pct"] == "3.12"
    assert first["management_fee_pa_pct"] == "0.22" and not first["partial"]
    assert second["three_months_pct"] == "0.00" and second["one_year_pct"] is None
    assert run("--fund", "HEDGED")["results"] == [second]
    assert run("--fund", "sample")["meta"]["returned"] == 2
    for term in ("", " ", "unknown"):
        run("--fund", term, code=2)
    run("--page", "2", code=2)
    assert "Stale" in run(today=date(2027, 1, 2))["meta"]["notice"]
    run(today=date(2026, 9, 1), code=6)
    for bad in ("", PAGE[:-10], PAGE.replace("0% PIR", "28% PIR"), PAGE.replace("after fees", "before fees"),
                PAGE.replace("1.00%", ""), PAGE.replace("0.22%", "-0.22%"),
                PAGE.replace('href="/funds/sample"', 'href="/funds/second"', 1),
                PAGE.replace("5Y", "7Y"), PAGE.replace("Sample &amp;", "Other &amp;", 1),
                PAGE.replace("N/A", "NIL"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
