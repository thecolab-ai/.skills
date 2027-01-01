#!/usr/bin/env python3
"""Check one NZ seafood collection response."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture option and price checks")
    response = cli.lookup(["frozen-whole"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live collection", error["message"])
        return 1
    print("[PASS] live NZD collection", response["meta"]["listed"], "pack options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
