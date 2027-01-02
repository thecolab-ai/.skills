#!/usr/bin/env python3
"""Fixture checks, then two bounded live reads, one from each workbook."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture quarters, regions, people, months, odd cells and errors")
    month = live("monthly flows", "monthly")
    if month:
        row = month["results"][0]
        assert row["grants"] > 0 and abs(sum(row["cancels_by_reason"].values()) - row["cancels"]) < 30, month
        print(f"[PASS] live monthly grants and cancellations, {row['month']}")
    reasons = live("quarterly reasons", "reasons")
    if reasons:
        assert len(reasons["results"]) >= 8 and "partial" not in reasons["meta"], reasons
        print(f"[PASS] live cancellation reasons, {reasons['results'][0]['quarter']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
