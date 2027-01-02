#!/usr/bin/env python3
"""Fixture checks, then one live read of every month."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture months, dashes and failures")
    out = live("every published month", "months")
    if out:
        assert len(out["results"]) >= 351 and out["meta"]["latest_data"] >= "2026-09-30"
        assert out["results"][0]["month"] == "2017-01"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
