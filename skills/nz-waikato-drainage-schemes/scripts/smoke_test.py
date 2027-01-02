#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.drainage()
    print("[PASS] fixture scheme, rating class and drains")
    return checks.live(cli.main, [
        ("paddock near Huntly", ["--at", "-37.5174,175.0975"]),
        ("Pukekapia 1 district", ["--district", "Pukekapia 1", "--limit", "20"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
