#!/usr/bin/env python3
"""Fixtures first, then one live notice found by name and read."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture list, layouts, odd dates, contact details and failures")
    data = live("search", "lacoste", "--kind", "trade-mark")
    if data is None:
        return 0
    assert data["meta"]["published_items"] >= 200 and data["results"], data["meta"]
    print(f"[PASS] live list has {data['meta']['published_items']} notices, newest {data['meta']['latest_data']}")
    item = live("read", data["results"][0]["url"])
    if item is not None:
        entries = item["results"][0]["entries"]
        assert entries and all(e["expires"] and e["accepted"] and e["number"] for e in entries)
        print(f"[PASS] live notice has {len(entries)} trade marks with dates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
