#!/usr/bin/env python3
"""Fixtures, then the live page. A page with no notices passes when its opening hours were read."""
import cli
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture outage notices")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print(f"[{'SKIP' if skip else 'FAIL'}] live page: {error['message']}")
        return 0 if skip else 1
    meta = data["meta"]
    good = meta["normal_hours"] and not meta["partial"]
    print(f"[{'PASS' if good else 'FAIL'}] live page: {meta['total']} notices, warnings {meta['warnings']}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
