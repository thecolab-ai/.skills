#!/usr/bin/env python3
"""Fixtures first, then a settled day and the monthly totals of a finished year."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture days, totals, gaps and failures")
    data = live("days", "2025-12-30", "2026-01-02")
    if data is None:
        return 0
    assert data["meta"]["returned"] == 4 and not data["meta"]["partial"], data["meta"]
    assert all(5_000 < row[side] < 60_000 for row in data["results"] for side in ("arrivals", "departures"))
    print(f"[PASS] live days over the 2026 new year, published to {data['meta']['latest_data']}")
    year = live("months", "2025")
    if year is not None:
        assert len(year["results"]) == 12 and all(row["matches_daily_rows"] for row in year["results"])
        print("[PASS] live monthly totals for 2025 match their daily rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
