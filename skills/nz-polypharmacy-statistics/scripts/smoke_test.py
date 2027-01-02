#!/usr/bin/env python3
"""Fixture checks, then one live read of the national tables."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture tables, misprinted count and failures")
    out = live("national shares", "rates", "--ethnicity", "all")
    if out:
        assert len(out["results"]) >= 12 and out["meta"]["latest_data"] >= "2025-12-31"
        assert all(0 < x["percent"] < 100 for x in out["results"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
