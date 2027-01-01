#!/usr/bin/env python3
"""Check the historical results against known totals."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture medal cards and finalist categories")
    response = cli.lookup(["--award", "supreme"])
    if "error" in response:
        error = response["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL] live results", error["message"])
        return 1
    if response["meta"]["listed"] != 96 or response["results"][0]["organisation"] != "Taste of the Alps":
        print("[FAIL] live 2026 count or Supreme recipient changed")
        return 1
    print("[PASS] live 2026 results and Supreme recipient")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
