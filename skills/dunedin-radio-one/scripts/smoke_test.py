#!/usr/bin/env python3
"""Check one fixture and one programme."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture time slots")
    data = cli.lookup(["--day", "Tuesday"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(data["results"]) > 0
    print("[PASS] live slots", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
