#!/usr/bin/env python3
"""Check offline scope and live providers."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture register and details")
    out = cli.run(["Housing"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] providers: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["displayed_register_rows"] >= len(out["results"]) > 0
    assert all(r["registration_status"] and len(r["performance_standards"]) == 5 for r in out["results"])
    print("[PASS] live CHRA providers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
