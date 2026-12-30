#!/usr/bin/env python3
"""Check the NZ register and one official wine record."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture registration and profile checks")
    response = cli.lookup(["--ip", "1004"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live register", error["message"])
        return 1
    row, = response["results"]
    if row["name"] != "Marlborough" or not row.get("renewal_due"):
        print("[FAIL] live profile mismatch")
        return 1
    print("[PASS] live domestic register and linked wine profile")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
