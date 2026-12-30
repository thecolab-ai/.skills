#!/usr/bin/env python3
"""Probe the public name search without logging practitioner details."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture profession, date and status")
    result = cli.run(["brook", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if not rows or not all(row["name"] and row["status"] and row["profession"] for row in rows):
        print("[FAIL] live practitioner search")
        return 1
    print("[PASS] live register", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
