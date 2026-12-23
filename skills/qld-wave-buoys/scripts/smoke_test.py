#!/usr/bin/env python3
"""Offline wave parser and one live download."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture timestamps, latest values, missing data and site selection")
    data = cli.lookup(["latest"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = data["results"]
    assert len(rows) == data["meta"]["file_sites"] > 0
    assert any(not r["stale"] and r["significant_height_m"] is not None for r in rows)
    print(f"[PASS] live wave heights from file with {len(rows)} sites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
