#!/usr/bin/env python3
"""Check offline scope and live removal stock."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture prices and ranges")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] removal stock: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["price_nzd"] > 0 and r["area_sqm"] for r in out["results"])
    print("[PASS] live removal stock")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
