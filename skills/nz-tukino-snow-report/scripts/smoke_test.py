#!/usr/bin/env python3
"""Fixtures, then the live report."""
import cli
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture snow report")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] live report: {error['message']}")
        return 0 if skip else 1
    row = data["results"][0]
    good = row["tows"] and row["road"]["label"] and not row["skipped"]
    print(f"[{'PASS' if good else 'FAIL'}] live Tukino report of {row['reported_local']}, skipped {row['skipped']}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
