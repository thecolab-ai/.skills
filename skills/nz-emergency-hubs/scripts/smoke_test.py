#!/usr/bin/env python3
"""Check a WREMO directory live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture mapping, coverage and failures")
    data = cli.lookup(["wellington"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][0]
    assert row["heading"] and row["location_or_notice"]
    print("[PASS] live WREMO Wellington", data["meta"]["total"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
