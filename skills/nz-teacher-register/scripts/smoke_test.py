#!/usr/bin/env python3
"""Probe the teacher register without logging individual records."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture registration, expiry, LAT and paging")
    result = cli.run(["--surname", "Feather", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not result["results"] or not all(r["registration_number"] for r in result["results"]):
        print("[FAIL] live teacher results")
        return 1
    print("[PASS] live teacher search", result["meta"]["returned"], "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
