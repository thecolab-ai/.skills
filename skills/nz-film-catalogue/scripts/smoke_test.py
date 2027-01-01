#!/usr/bin/env python3
"""Check one fixture and one film page."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture film and paging")
    data = cli.lookup(["show", "whale-rider"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["results"][0]["title"] == "Whale Rider" and data["results"][0]["credits"]
    print("[PASS] live films", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
