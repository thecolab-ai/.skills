#!/usr/bin/env python3
"""Check Kānoa monthly workbook."""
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
        print("[FAIL] live managed projects", error["message"])
        return 1
    print("[PASS] live managed projects", response["meta"]["listed"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
