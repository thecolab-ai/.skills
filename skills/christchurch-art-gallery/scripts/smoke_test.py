#!/usr/bin/env python3
"""Bounded event calendar probe."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture calendar, notice and session dates")
    data = cli.lookup(["list"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["results"] and all(r["title"] and r["when"] for r in data["results"])
    print("[PASS] live event titles and date text")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
