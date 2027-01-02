#!/usr/bin/env python3
"""Fixture checks, then one live read of the newest national figures."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture percentages, dates and failures")
    out = live("newest screening coverage", "latest", "--group", "Total")
    if out:
        assert {x["programme"] for x in out["results"]} == {"breast", "bowel", "cervical"}
        assert all(30 < x["percent"] < 100 for x in out["results"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
