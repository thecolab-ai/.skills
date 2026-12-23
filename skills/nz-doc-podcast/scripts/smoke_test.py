#!/usr/bin/env python3
"""Check one fixture and one feed download."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture NZ date, duration and topic search")
    data = cli.lookup(["--episode", "1"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    first, = data["results"]
    assert data["meta"]["feed_total"] >= 37 and "Marine species" in first["title"]
    print("[PASS] live podcast archive and first episode")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
