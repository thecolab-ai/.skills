#!/usr/bin/env python3
"""Verify fixtures before a single FMNZ page request."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture schedules, filters and failures")
    try:
        rows = cli.fetch()
        assert {row["island"] for row in rows} == {"North", "South"}
        assert all(row["opens"] and row["location"] and row["market_url"] for row in rows)
        print(f"[PASS] live FMNZ directory with {len(rows)} markets")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] directory check: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
