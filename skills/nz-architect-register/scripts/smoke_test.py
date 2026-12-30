#!/usr/bin/env python3
"""Probe the public name search without logging architect details."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture number, initial registration and status")
    result = cli.run(["Brook", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if not rows or not all(row["number"] and row["status"] and row["last_name"] for row in rows):
        print("[FAIL] live architect search")
        return 1
    print("[PASS] live register", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
