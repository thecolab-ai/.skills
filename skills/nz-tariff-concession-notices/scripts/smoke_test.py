#!/usr/bin/env python3
"""Fixtures first, then the live list and one search of its latest notices."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture list, schedule layouts, misprinted dates, lost documents and failures")
    data = live("list", "--limit", "5")
    if data is None:
        return 0
    assert data["meta"]["published_items"] >= 400 and all(r["number"] for r in data["results"]), data["meta"]
    print(f"[PASS] live list has {data['meta']['published_items']} notices, newest {data['meta']['latest_data']}")
    item = live("read", data["results"][0]["url"])
    if item is not None:
        row = item["results"][0]
        assert row["dated"] and row["entries"] and all(e["reference"] and e["goods"] for e in row["entries"]), row
        print(f"[PASS] live {row['kind']} {row['number']} has {len(row['entries'])} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
