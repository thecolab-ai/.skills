#!/usr/bin/env python3
"""Fixtures first, then the live media list and one release from it."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture channels, archive, paging, items and failures")
    data = live("media", "cocaine", "--limit", "1")
    if data is None:
        return 0
    assert data["meta"]["published_items"] >= 300 and not data["meta"]["partial"], data["meta"]
    print(f"[PASS] live media list has {data['meta']['published_items']} releases, newest {data['meta']['latest_data']}")
    item = live("read", data["results"][0]["url"])
    if item is not None:
        assert item["results"][0]["published"] == data["results"][0]["published"] and len(item["results"][0]["text"]) > 200
        print("[PASS] live release text matches its listed date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
