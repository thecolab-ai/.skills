#!/usr/bin/env python3
"""Check Health Consultation Hub finder."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture notice date checks")
    response = cli.lookup([])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live consultation page", error["message"])
        return 1
    print("[PASS] live consultation page", response["meta"]["returned"], "notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
