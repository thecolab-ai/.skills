#!/usr/bin/env python3
"""Fixture tests, then two small live lookups."""
import cli
import test_contract
import testkit

PROBES = [
    ("marks near Cherry Bay, Lake Rotoiti", ["marks", "--lat", "-38.03", "--lon", "176.40"],
     lambda d: any("Ski Lane" in (r["mark_type"] or "") for r in d["results"])),
    ("area at Tumoana Point", ["areas", "--lat", "-38.04", "--lon", "176.36"],
     lambda d: any("Rotoiti" in r["location"] for r in d["results"])),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
