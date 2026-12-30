#!/usr/bin/env python3
"""Check Electricity Authority archive response."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture consultation and paging checks")
    response = cli.lookup(["past", "--search", "levy"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live consultation archive", error["message"])
        return 1
    print("[PASS] live consultation archive", response["meta"]["returned"], "notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
