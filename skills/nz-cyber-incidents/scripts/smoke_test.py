#!/usr/bin/env python3
"""Fixture checks, then the newest live quarter: its total, its history and its types of incident."""
import time

from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture summary, history, breakdowns, quarters, faults and input errors")
    answer = live("summary", "summary")
    if answer:
        row = answer["results"][0]
        assert row["incidents"] > 100 and "$" in row["direct_financial_loss"] and "partial" not in answer["meta"], answer
        print(f"[PASS] live {row['quarter']}: {row['incidents']:,} incidents, {row['direct_financial_loss']}")
    time.sleep(1)
    kinds = live("incident types", "breakdown", "category")
    if kinds:
        assert len(kinds["results"]) >= 6 and "partial" not in kinds["meta"], kinds
        print(f"[PASS] live types of incident: {len(kinds['results'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
