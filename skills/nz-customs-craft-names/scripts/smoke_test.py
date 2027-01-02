#!/usr/bin/env python3
"""Fixtures first, then the live list."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture list, kinds of match, dates and failures")
    data = live("find", "NZ1", "--match", "exact")
    if data is None:
        return 0
    assert data["meta"]["distinct"] > 10_000, data["meta"]
    assert data["results"] == [{"name": "NZ1", "match": "exact", "times_listed": 1}], data["results"]
    print(f"[PASS] live list written {data['meta'].get('latest_data', '(no date)')} has {data['meta']['distinct']} names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
