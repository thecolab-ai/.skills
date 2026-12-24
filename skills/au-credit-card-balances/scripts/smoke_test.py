#!/usr/bin/env python3
"""Check C1.2 categories and matching break notices."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures"
    data, breaks = [(path / f"c1.2-{n}.csv").read_text(encoding="utf-8") for n in ("data", "series-breaks")]
    today = date(2026, 12, 23)
    rows, _ = cli.balances(data, None, today)
    assert rows[0]["total_balances_aud_million"] == "34148.2" and rows[1]["active_accounts_thousands"] == "522.7"
    notices, _ = cli.breaks(breaks, "2025-11", today)
    assert len(notices) == 1 and notices[0]["break_type"] == "B"
    return data, breaks


def main():
    check_fixtures()
    print("[PASS] fixture balance columns and reporting break")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == 2 and result["meta"]["breaks"]["total"] > 0
    print("[PASS] live RBA C1.2", result["meta"]["latest_data"], result["meta"]["period_count"], "months")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
