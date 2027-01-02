#!/usr/bin/env python3
"""Fixtures first, then the live calendars."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture calendars, misprints, gaps and failures")
    data = live("dates")
    if data is None:
        return 0
    cycles = [row["cycle"] for row in data["results"]]
    assert cycles.count("monthly") >= 6 and {"six-monthly", "annual"} <= set(cycles), data["meta"]
    print(f"[PASS] live calendars dated {data['meta'].get('latest_data', '(no date)')} hold {len(cycles)} periods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
