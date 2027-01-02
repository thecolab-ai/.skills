#!/usr/bin/env python3
"""Fixture tests, then one live reading of all stations."""
import cli
import test_contract
import testkit

PROBES = [
    ("current wind", [], lambda d: d["results"] and all(r["current"] and 0 <= r["wind_speed_kmh"] < 250 for r in d["results"])),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
