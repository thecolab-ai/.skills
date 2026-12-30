#!/usr/bin/env python3
"""Check one live Beachwatch trend."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture history and annual grades")
    data = cli.lookup(["--site","One Mile Beach"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert data["meta"]["returned"] == len(rows)
    print("[PASS]", len(rows), "annual grades at One Mile Beach, newest", rows[0] if rows else "unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
