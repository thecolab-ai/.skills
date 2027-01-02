#!/usr/bin/env python3
"""Fixture checks, then one live read of every district for one indicator."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture rates, periods and failures")
    out = live("heart failure by district", "rates", "--indicator", "heart failure")
    if out:
        assert len(out["results"]) >= 18 and out["meta"]["latest_data"] >= "2025-12-31"
        assert all(x["rate"] is None or 50 < x["rate"] < 2000 for x in out["results"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
