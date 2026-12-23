#!/usr/bin/env python3
"""Check both ATO loan pages and a small set of annual lookups."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {kind: (fixtures / f"{kind}.html").read_text(encoding="utf-8") for kind in cli.PAGES}
    today = date(2026, 12, 23)
    old, basis = cli.parse_page(pages["repayment"], "repayment", "2024–25", today)
    assert len(old) == 19 and "total repayment income" in basis["basis"]
    assert old[1]["repayment"] == "1.0%"
    new, basis = cli.parse_page(pages["repayment"], "repayment", "2026–27", today)
    assert len(new) == 4 and "Marginal" in basis["basis"]
    assert new[-1]["repayment"] == "10% of your total repayment income"
    rates, _ = cli.parse_page(pages["indexation"], "indexation", "2023", today)
    assert rates == [dict(applies_on="2023-06-01", indexation_rate="3.2% (previously 7.1%)")]
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture old and marginal schedules and revised indexation")
    for args in [["repayment", "2026-27"], ["indexation", "2026"]]:
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        assert len(result["results"]) == result["meta"]["total"] > 0
        print("[PASS] live", result["meta"]["caption"], result["meta"]["total"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
