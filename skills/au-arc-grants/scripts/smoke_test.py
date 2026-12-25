#!/usr/bin/env python3
"""Check one ARC record."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture grants and search pages")
    data = cli.lookup(["--code", "LP150100078"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = data["results"]
    assert row["code"] == "LP150100078"
    print("[PASS]", row["code"], row["grant_status"], row["announced_aud"], row["current_aud"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
