#!/usr/bin/env python3
"""Fixture checks, then bounded live reads of the newest items and one advice register."""
from test_contract import check_fixtures, check_newest
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture feeds, search, pages and registers")
    newest = live("newest items", "recent")
    if newest:
        check_newest(newest)
        for reason in newest["meta"]["skipped_records"]:
            if "blocked after" in reason:
                print(f"[SKIP] live {reason}")
    april = live("advice sent in April 2026", "advice", "--month", "2026-04", "--minister", "health")
    if april:
        assert april["meta"]["full_list"] and len(april["results"]) >= 40
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
