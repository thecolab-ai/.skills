#!/usr/bin/env python3
"""Check one GIDI workbook response."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture column and amount checks")
    response = cli.lookup([])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live workbook", error["message"])
        return 1
    print("[PASS] live workbook", response["meta"]["listed"], "projects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
