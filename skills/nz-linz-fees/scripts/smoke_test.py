#!/usr/bin/env python3
"""Verify the live schedule with all six sections."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture fees, notes and date")
    out = cli.run([])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] fees: {error['message']}")
        return 0 if skip else 1
    assert len({r["section"] for r in out["results"]}) == 6
    assert len(out["results"]) == out["meta"]["listed"] > 0
    print("[PASS] live LINZ fee tables")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
