#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.sections()
    print("[PASS] fixture network sections")
    return checks.live(cli.main, [
        ("Ruahine Street", ["--street", "Ruahine St"]),
        ("proposed sections", ["--status", "proposed", "--limit", "5"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
