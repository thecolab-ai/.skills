#!/usr/bin/env python3
"""Fixture checks, then one live request for the outage table."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture dates, times, empty lists, odd rows and errors")
    data = live("planned")
    if data.get("error", {}).get("code") in (4, 5):
        print(f"[SKIP] live list: {data['error']['message']}")
        return 0
    assert "error" not in data, data
    assert all(r["date"] and r["time_printed"] and (r["area"] or r["streets"]) for r in data["results"])
    print(f"[PASS] live list: {data['meta']['outages_on_page']} outages on the page, {data['meta']['total']} from today on")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
