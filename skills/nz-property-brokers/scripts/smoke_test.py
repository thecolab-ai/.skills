#!/usr/bin/env python3
"""Check rental fixtures and the first page of live listings."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture listing and paging checks")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] rentals: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["display_address"] and r["weekly_rent_nzd"] > 0 for r in out["results"])
    print("[PASS] live rental listings with weekly NZD rents")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
