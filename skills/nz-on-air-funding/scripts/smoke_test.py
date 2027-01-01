#!/usr/bin/env python3
"""Test a local decision and one live search."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture amount, company, month and subtype")
    data = cli.lookup(["search", "Shortland Street"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert any("Shortland Street" in row["title"] and row["amount_nzd"] > 0
               and row["month"] for row in data["results"])
    print("[PASS] live Shortland Street decision, amount and month")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
