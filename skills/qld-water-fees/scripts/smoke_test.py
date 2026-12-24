#!/usr/bin/env python3
"""Read the current annual water fees file."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture financial year, duplicate products, zero fees and download errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    m = data["meta"]
    assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
    assert m["returned"], m
    assert any(r["product_id"] and r["fee"] for r in data["results"])
    print("[PASS] live annual water fees", m["returned"], "of", m["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
