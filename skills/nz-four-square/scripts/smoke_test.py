#!/usr/bin/env python3
"""Bounded directory and one branch probe."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture directory, branch, holidays and errors")
    try:
        index = cli.stores(cli.page(cli.FINDER))
        assert "bluff" in index and len(index) > 100
        print(f"[PASS] live directory with {len(index)} stores")
        store = index["bluff"]
        branch = cli.detail(cli.page(store["url"]), store)
        assert len(branch["hours"]) == 7
        print("[PASS] live Bluff seven-day schedule")
    except cli.HolidayHoursError as exc:
        print(f"[FAIL] live Bluff hours upstream unavailable: {exc} {store['url']}")
        return 5
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    except (ValueError, AssertionError) as exc:
        print(f"[FAIL] store directory or hours changed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
