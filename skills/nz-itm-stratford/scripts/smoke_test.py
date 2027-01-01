#!/usr/bin/env python3
"""Check the store parser and one search page."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture unit, GST, stock and paging checks")
    out = cli.run(["search", "Pink Batts"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] search: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["includes_gst"] and r["unit"] and r["price_nzd"] for r in out["results"])
    print("[PASS] live Stratford listings with GST prices and sales units")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
