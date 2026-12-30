#!/usr/bin/env python3
"""NSW track directory and live detail."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture search and details")
    data = cli.lookup(["details", "birrawanna-walking-track"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = data["results"]
    assert row["grading"]["Gradient"]
    print("[PASS] live", data["meta"]["total"], row["name"], row["summary"]["Distance"], row["summary"]["Grade"], row["grading"]["Steps"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
