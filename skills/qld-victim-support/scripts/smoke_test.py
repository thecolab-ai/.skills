#!/usr/bin/env python3
"""Read the current victim support listings file."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture region differences, support tags, missing contacts and download errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    m = data["meta"]
    assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
    assert m["returned"] and not m["warnings"], m
    assert any(r["service_regions"] and r["website"] for r in data["results"])
    print("[PASS] live victim support listings", m["returned"], "of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
