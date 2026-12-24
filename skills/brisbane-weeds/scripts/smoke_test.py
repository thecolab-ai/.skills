#!/usr/bin/env python3
"""Check fixtures and the entire current Brisbane weeds export."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture aliases, traits, missing fields and error paths")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data["error"]
    m = data["meta"]
    assert m["paging_complete"] and len(data["results"]) == m["total"] > 0
    assert all(r["botanical_name"] and r["common_name"] for r in data["results"])
    print("[PASS] live council weed records", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
