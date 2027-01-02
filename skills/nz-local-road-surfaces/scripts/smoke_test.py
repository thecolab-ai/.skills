#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.sections()
    print("[PASS] fixture road sections")
    return checks.live(cli.main, [
        ("Waikaremoana Road", ["--road", "Waikaremoana Road", "--council", "Whakatane"]),
        ("unsealed Gore roads", ["--council", "Gore", "--surface", "unsealed", "--limit", "2"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
