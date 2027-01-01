#!/usr/bin/env python3
"""Verify the shop and card prices."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture contact, from and sale prices")
    out = cli.run(["plywood"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] shop: {error['message']}")
        return 0 if skip else 1
    assert all(r["basis"] and r["url"].startswith(cli.URL + "/p/") for r in out["results"])
    assert 0 < len(out["results"]) <= out["meta"]["listed"]
    print("[PASS] live NZ Timber shop")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
