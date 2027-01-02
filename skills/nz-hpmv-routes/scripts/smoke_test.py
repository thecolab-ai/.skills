#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.roads()
    test_contract.highways()
    print("[PASS] fixture roads, highways and comments")
    return checks.live(cli.main, [
        ("Avalon Drive in Hamilton", ["road", "Avalon Drive", "--council", "Hamilton"]),
        ("State Highway 5", ["highway", "5", "--limit", "5"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
