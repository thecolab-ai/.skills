#!/usr/bin/env python3
"""Check the finder notice and one complete hub feed."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture finder labels, invitation restrictions and prices")
    try:
        stamp, banner, stale, rows = cli.fetch()
        assert rows and any(r["boxes"] for r in rows)
        print(f"[PASS] live finder with {len(rows)} hubs updated {stamp}, stale={stale}")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, KeyError, TypeError, AssertionError, OverflowError) as exc:
        print(f"[FAIL] hub data: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
