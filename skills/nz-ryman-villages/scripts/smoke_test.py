#!/usr/bin/env python3
"""Check offline village listings and a live Auckland search."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture development labels and options")
    out = cli.run(["Auckland"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] search: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["address"] and r["listed_options"] and r["url"] for r in out["results"])
    print("[PASS] live Ryman Auckland directory")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
