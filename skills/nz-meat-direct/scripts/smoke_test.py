#!/usr/bin/env python3
"""Check a listed product."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture product prices and sale labels")
    response = cli.lookup(["price", "beef-mince-premium"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live price", error["message"])
        return 1
    print("[PASS] live price", response["meta"]["total"], "options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
