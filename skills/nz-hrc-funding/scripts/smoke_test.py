#!/usr/bin/env python3
"""Check one HRC calendar response."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture round and stage checks")
    response = cli.lookup(["find"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live calendar", error["message"])
        return 1
    print("[PASS] live calendar", response["meta"]["listed"], "rounds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
