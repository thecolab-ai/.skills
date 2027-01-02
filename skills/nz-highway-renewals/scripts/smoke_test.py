#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.works()
    print("[PASS] fixture programme sections")
    return checks.live(cli.main, [
        ("SH35 sections", ["--highway", "35", "--limit", "3"]),
        ("works near Hamilton", ["--near", "-37.787,175.279", "--radius-m", "15000", "--limit", "2"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
