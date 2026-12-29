#!/usr/bin/env python3
"""Check Far North water lists live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture list sections, dates and failures")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["paging_complete"] and data["results"]
    print("[PASS] live Far North list entries", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
