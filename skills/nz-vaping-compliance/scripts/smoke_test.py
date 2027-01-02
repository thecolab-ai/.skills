#!/usr/bin/env python3
"""Fixture checks, then two bounded live reads."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture quarters, totals and failures")
    latest = live("newest quarter", "latest")
    if latest:
        assert {x["measure"] for x in latest["results"]} == {"visits", "controlled-purchases", "infringements"}
        assert all(x["value"] > 0 for x in latest["results"]) and latest["meta"]["latest_data"] >= "2026-09-30"
    totals = live("printed yearly totals", "totals")
    if totals:
        assert len(totals["results"]) >= 9
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
