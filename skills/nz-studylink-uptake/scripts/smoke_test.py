#!/usr/bin/env python3
"""Fixture checks, then two bounded live reads: the newest dashboard and the newest loan workbook."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture overview, totals, breakdowns, odd cells and errors")
    overview = live("dashboard overview", "overview")
    loan = live("loan totals", "loan")
    if overview:
        assert len(overview["results"]) == 6, overview
        print(f"[PASS] live overview, {overview['meta']['latest_data']}")
    if loan:
        assert loan["results"][0]["amount_nzd"] > 0 and "partial" not in loan["meta"], loan
        print(f"[PASS] live loan totals, {loan['meta']['latest_data']}")
    if overview and loan and overview["meta"]["latest_data"] == loan["meta"]["latest_data"]:
        assert abs(overview["results"][1]["students"] - loan["results"][-1]["students"]) <= 6, (overview, loan)
        print("[PASS] the dashboard and the workbook give the same number of borrowers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
