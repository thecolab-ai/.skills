#!/usr/bin/env python3
"""Check offline NZQA fields and a small live name search."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture provider names, ID, category and Code statement")
    result = cli.run(["--name", "Nelson College", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live provider search", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if not rows or not all(row["name"] and row["provider_id"] for row in rows):
        print("[FAIL] live provider listings")
        return 1
    print("[PASS] live provider listings", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
