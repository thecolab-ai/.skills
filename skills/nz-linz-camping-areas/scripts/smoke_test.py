#!/usr/bin/env python3
"""Fixtures, then the live page."""
import cli
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture camping areas")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] live page: {error['message']}")
        return 0 if skip else 1
    good = data["results"] and not data["meta"]["partial"]
    print(f"[{'PASS' if good else 'FAIL'}] live page of {data['meta']['latest_data']}: {len(data['results'])} areas, "
          f"warnings {data['meta']['warnings']}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
