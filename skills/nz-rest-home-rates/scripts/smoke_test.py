#!/usr/bin/env python3
"""Verify the live notice with both regional tables."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture rates, exceptions and date")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] rates: {error['message']}")
        return 0 if skip else 1
    assert {r["part"] for r in out["results"]} == {1, 2}
    assert len(out["results"]) == out["meta"]["listed"] > 0
    print("[PASS] live Ministry of Health maximum contribution tables")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
