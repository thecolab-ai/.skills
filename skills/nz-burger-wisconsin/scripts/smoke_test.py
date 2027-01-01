#!/usr/bin/env python3
"""Read the branch directory once."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture closure notes and split shifts")
    response = cli.lookup(["Auckland"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live directory", error["message"])
        return 1
    print("[PASS] live directory", response["meta"]["listed"], "locations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
