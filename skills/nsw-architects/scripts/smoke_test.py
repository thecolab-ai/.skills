#!/usr/bin/env python3
"""Verify a public company search on the Board register."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--firm", "Bates Smart", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert data["meta"]["returned"] > 0
    assert all(r["nominated_architect"] and "BATES" in r["business_name"].upper() for r in data["results"])
    print("[PASS] live nominations", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
