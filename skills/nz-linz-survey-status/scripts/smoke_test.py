#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.surveys()
    print("[PASS] fixture projects, imagery and LiDAR")
    return checks.live(cli.main, [
        ("surveys over Blenheim", ["--at", "-41.51,173.96"]),
        ("Canterbury projects", ["--name", "Canterbury", "--kind", "projects"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
