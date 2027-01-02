#!/usr/bin/env python3
"""Fixture checks, then one live read of the newest yearly summary."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture tables, disputed numbers and failures")
    out = live("events by service", "services")
    if out:
        assert len(out["results"]) >= 5 and out["meta"]["latest_data"] >= "2025-06-30" and out["meta"]["total_events"] > 1000
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
