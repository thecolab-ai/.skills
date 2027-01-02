#!/usr/bin/env python3
"""Fixture checks, then one bounded live read of the newest list of one portfolio (three pages)."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture lists, layouts, weeks, faults and input errors")
    answer = live("newest list", "reports", "--portfolio", "Social Development and Employment")
    if answer:
        assert answer["results"] and all(r["title"] for r in answer["results"]), answer
        assert any((r["report_number"] or "").startswith("REP/") for r in answer["results"]), answer
        print(f"[PASS] live list for {answer['meta']['latest_data']}: {len(answer['results'])} reports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
