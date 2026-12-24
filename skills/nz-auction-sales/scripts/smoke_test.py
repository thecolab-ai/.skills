#!/usr/bin/env python3
"""Check offline sales and live first page."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture sales and paging checks")
    out = cli.run(["search"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] search: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert all(r["address"] and (r["sold_nzd"] is None or r["sold_nzd"] > 0) for r in out["results"])
    print("[PASS] live AgentProp sold prices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
