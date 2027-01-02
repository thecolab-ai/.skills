#!/usr/bin/env python3
"""Fixture checks, then a small live check of StudyLink's hardship pages."""
import sys

import cli
from studylink import SourceError
from test_contract import check_fixtures


def live(label, argv, check):
    try:
        args = cli.build_parser().parse_args(argv)
        check(*args.action(args))
    except SourceError as exc:
        if exc.code in (4, 5):
            print(f"[SKIP] {label}: {exc}")
            return True
        print(f"[FAIL] {label}: {exc}")
        return False
    print(f"[PASS] {label}")
    return True


def rates(results, meta):
    assert len(results) >= 8 and len(meta["situations"]) >= 6, results
    assert all(50 < row["after_tax"] < 2000 for row in results)
    assert {"both partners together", "each partner", "the student"} == {row["paid_to"] for row in results}


def deductions(results, meta):
    assert results[0]["household"] == "Couples" and results[0]["total_rows"] > 20, results
    assert results[0]["rows"] and results[0]["rule"] and meta["latest_data"]


def main() -> int:
    check_fixtures()
    print("[PASS] fixture rates, deduction tables, partial answers and errors")
    done = [live("live weekly rates", ["rates"], rates),
            live("live couples deduction table", ["deductions", "--household", "couple"], deductions)]
    return 0 if all(done) else 1


if __name__ == "__main__":
    sys.exit(main())
