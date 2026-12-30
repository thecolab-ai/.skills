#!/usr/bin/env python3
"""Read one bag's public menu."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture weekly menu and hidden dates")
    response = cli.lookup(["gourmet"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live menu", error["message"])
        return 1
    print("[PASS] live Gourmet menu", response["meta"]["week_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
