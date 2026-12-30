#!/usr/bin/env python3
"""Verify one public page without logging director names."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture criteria, dates and omissions")
    result = cli.run(["Smith", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if not rows or not all(row["listed_name"] and row["start_date"] and row["end_date"] for row in rows):
        print("[FAIL] live listing fields")
        return 1
    print("[PASS] live disqualified director listings", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
