#!/usr/bin/env python3
"""Check a single homepage price table."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture sale, ambiguous units and conflicting amounts")
    response = cli.lookup([])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live table", error["message"])
        return 1
    if response["meta"]["listed"] and not any(r["price_nzd"] and r["unit"] for r in response["results"]):
        print("[FAIL] live table has no verified unit prices")
        return 1
    print("[PASS] live Gill Brothers table", response["meta"]["listed"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
