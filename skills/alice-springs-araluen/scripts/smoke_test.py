#!/usr/bin/env python3
"""Exercise the parser fixtures before reading the current public grid."""
import cli
from test_contract import check_listing_changes, checks


def main():
    checks()
    check_listing_changes()
    print("[PASS] fixture: grid, event conditions and failures")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["listed"] and m["paging_complete"]
    assert all(r["day"] and r["url"].startswith(cli.URL) for r in data["results"])
    print("[PASS] live: Araluen grid", m["returned"], "of", m["listed"], "cards", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
