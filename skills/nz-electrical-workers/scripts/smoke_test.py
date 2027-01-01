#!/usr/bin/env python3
"""Probe the EWRB register without printing worker details."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture registration numbers, missing values and licence flags")
    result = cli.run(["--surname", "Brook", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not result["results"] or not all(row["licensed"] in ("Yes", "No") for row in result["results"]):
        print("[FAIL] live EWRB licence flags")
        return 1
    print("[PASS] live EWRB search", result["meta"]["returned"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
