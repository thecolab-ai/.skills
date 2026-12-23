#!/usr/bin/env python3
"""Check the trimmed pages offline and a long-term exhibition live."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture closure, dates and price tiers")
    data = cli.lookup(["show", "gallipoli-scale-our-war"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = data["results"]
    assert "Gallipoli" in row["title"] and row["where"] and row["cost"]
    print("[PASS] live Gallipoli location and cost")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
