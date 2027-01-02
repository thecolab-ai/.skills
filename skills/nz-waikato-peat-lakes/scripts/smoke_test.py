#!/usr/bin/env python3
"""Fixture checks, then two small live lookups."""
import checks
import cli
import test_contract


def main() -> int:
    test_contract.catchments()
    print("[PASS] fixture lake catchments, overlay and soil")
    return checks.live(cli.main, [
        ("point near Ngāroto", ["--at", "-37.94,175.303"]),
        ("peat lakes", ["--type", "Peat"]),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
