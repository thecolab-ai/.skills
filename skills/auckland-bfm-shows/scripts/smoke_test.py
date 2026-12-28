#!/usr/bin/env python3
"""Test timetable fixtures and fetch one undated week."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture weekly slots and conflicts")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert {row["day"] for row in data["results"]} == set(cli.DAYS)
    assert not data["meta"]["partial"], data["meta"]
    print("[PASS] live", len(data["results"]), "slots,", data["meta"]["conflicts"], "conflicts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
