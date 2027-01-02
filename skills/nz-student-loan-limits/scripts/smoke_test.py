#!/usr/bin/env python3
"""Fixture checks, then a small live check of StudyLink's Student Loan pages."""
import sys

import cli
from studylink import SourceError
from test_contract import check_fixtures


def live(label, check):
    try:
        check()
    except SourceError as exc:
        if exc.code in (4, 5):
            print(f"[SKIP] {label}: {exc}")
            return True
        print(f"[FAIL] {label}: {exc}")
        return False
    print(f"[PASS] {label}")
    return True


def limits():
    args = cli.build_parser().parse_args(["limits", "--component", "living-costs"])
    results, meta = cli.limits(args)
    assert results[0]["unit"] == "NZD" and results[0]["per"] == "week" and 250 < results[0]["amount"] < 1000, results
    assert results[0]["page_modified"] and "missing" in meta


def efts():
    results, _ = cli.rules(cli.build_parser().parse_args(["rules", "efts", "--find", "7 EFTS"]))
    assert results and all(entry["text"] for entry in results)


def main() -> int:
    check_fixtures()
    print("[PASS] fixture limits, partial answers and errors")
    return 0 if all([live("live living costs limit", limits), live("live EFTS rules", efts)]) else 1


if __name__ == "__main__":
    sys.exit(main())
