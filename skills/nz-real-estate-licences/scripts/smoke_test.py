#!/usr/bin/env python3
"""Check the register with one public company search."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture REA search, pagination and licence")
    result = cli.run(["--business", "Bayleys", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not any("bayleys" in r["business"].lower() for r in result["results"]):
        print("[FAIL] live business search")
        return 1
    print("[PASS] live REA company results", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
