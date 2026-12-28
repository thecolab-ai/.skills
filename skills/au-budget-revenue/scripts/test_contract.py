#!/usr/bin/env python3
"""Offline Budget Paper No. 1 checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixtures


def invoke(sources, expected, args=("cash", "2026-27"), year=2026):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli, "fetch_text", side_effect=sources) as fetch:
        clock.now.return_value = datetime(year, 12, 23)
        code = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert code == expected and fetch.call_count == len(sources), data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not data["results"] and data["error"]["code"] == code
        return data


def check():
    sources = check_fixtures()
    cash, accrual = sources["cash"], sources["accrual"]
    # Even a valid-looking CSV must belong to this budget table.
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (PAGE.encode(), "text/html", cli.PAGE), (cash.encode(), "text/csv", cli.PAGE)]):
        assert cli.lookup(["cash", "2026-27"])["error"]["code"] == 6
    first = invoke([PAGE, cash], 0, ["cash", "2026-27", "--match", "GST"])
    assert first["meta"]["estimate"] and first["results"][0]["aud_millions"] == 103249
    assert first["meta"]["total"] == 29 and first["meta"]["returned"] == 1
    old = invoke([PAGE, accrual], 0, ["accrual", "2024–25"], 2027)
    assert not old["meta"]["estimate"] and old["meta"]["past_budget_year"]
    assert old["results"][-1]["aud_millions"] == 733010
    invoke([], 2, ["invalid", "2026-27"])
    invoke([], 2, ["cash", "2026-28"])
    invoke([PAGE, cash], 2, ["cash", "2030-31"])
    invoke([PAGE, cash], 2, ["cash", "2026-27", "--match", "unknown"])
    for page in ("", PAGE + PAGE, PAGE.replace("t1.csv", "t3.csv"), PAGE.replace("2026&ndash;27", "2027&ndash;28"),
                 PAGE + '<a rel="next">Next</a>', PAGE + '<a rel=next href="?page=2">More</a>'):
        invoke([page], 6)
    for broken in ("", accrual, cash.replace("($m)", "(%)"), cash.replace("2026-27 (est)", "2026-27"),
                   cash.replace("2025-26", "2024-25"), cash.replace("798098", "798102"),
                   cash.replace("Interest", "Expenses"), cash.rsplit(",", 1)[0]):
        invoke([PAGE, broken], 6)
    for year in ("2026/27", "2026 — 27", "2026‑27"):
        item = invoke([PAGE, cash], 0, ["cash", year, "--match", "“Fūel–excise”"])
        assert item["meta"]["financial_year"] == "2026-27"
        assert item["results"] == [{"category": "Fuel excise", "aud_millions": 27800}]
    for bad in (cash.replace("103249", ""), cash.replace("103249,", ""), cash.replace("103249", "n/a")):
        partial = invoke([PAGE, bad], 0)
        assert partial["meta"]["skipped"] == ["Goods and services tax"]
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["complete_table"]
        assert partial["meta"]["total"] == 29 and len(partial["results"]) == 28
        assert partial["results"][-1]["aud_millions"] == 798098
        invoke([PAGE, bad], 6, ["cash", "2026-27", "--match", "GST"])
    assert invoke([PAGE, cash.replace("737101", "n/a")], 0)["meta"]["skipped"] == ["Taxation receipts"]

    root = Path(__file__).parents[1] / "tests/fixtures"
    pct = (root / "cash-gdp.csv").read_text()
    revenue = (root / "accrual-gdp.csv").read_text()
    flags = ["cash", "2026-27", "--gdp"]
    shares = invoke([PAGE, pct], 0, flags)
    assert shares["meta"]["estimate"] and shares["meta"]["total"] == 17
    assert shares["meta"]["source_url"].endswith("t2.csv") and shares["meta"]["units"] == "percent of GDP"
    assert shares["results"][-1] == {"category": "Total receipts", "percent_gdp": 25.8}
    # Independently rounded shares can differ by one tenth of a percentage point.
    invoke([PAGE, pct.replace(",23.8,2,25.8", ",23.8,2,25.9")], 0, flags)
    invoke([PAGE, pct.replace(",23.8,2,25.8", ",23.8,2,28.5")], 6, flags)
    invoke([PAGE, revenue.replace(",24.4,1.9,26.3", ",24.4,1.9,2.63")], 6,
           ["accrual", "2026-27", "--gdp"])
    historic = invoke([PAGE, revenue], 0, ["accrual", "2024-25", "--gdp", "--match", "Total revenue"])
    assert not historic["meta"]["estimate"] and historic["meta"]["source_url"].endswith("t4.csv")
    assert historic["results"] == [{"category": "Total revenue", "percent_gdp": 26.4}]
    assert cli.valid_year("1999-00") and not cli.valid_year("1999-01")
    invoke([PAGE.replace("t2.csv", "t1.csv")], 6, flags)
    for wrong in (revenue, cash, pct.rsplit(",", 1)[0], pct.replace("(%)", "($m)"), pct.replace("2026-27 (est)", "2026-27"),
                  pct.replace(",23.8,2,", ",23.8,")):
        invoke([PAGE, wrong], 6, flags)
    missing = pct.replace(",23.8,2,", ",,2,")
    assert invoke([PAGE, missing], 0, flags)["meta"]["skipped"] == ["Total tax receipts"]
    with patch.object(cli, "fetch_text", side_effect=[PAGE, missing]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(flags) == 0
    assert "25.8%" in out.getvalue() and "Skipped 1 due to invalid values: Total tax receipts" in out.getvalue()
    invoke([cli.nzfetch.Blocked("blocked")], 4)
    invoke([PAGE, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke([PAGE, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-budget-revenue", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
