#!/usr/bin/env python3
"""Check offline scope and live NZCB."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture profiles and search")
    out = cli.run(["profile", "nixon-builders-limited"])
    if "error" in out:
        error = out["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] NZCB: {error['message']}")
        return 0 if skip else 1
    assert out["meta"]["total"] >= len(out["results"]) > 0
    assert out["results"][0]["name"] and out["meta"]["latest_data"]
    print("[PASS] live NZCB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
