#!/usr/bin/env python3
"""Fixture tests, then two small live lookups."""
import cli
import test_contract
import testkit

PROBES = [
    ("Picton stops", ["stops", "--town", "Picton"], lambda d: any("i-SITE" in r["stop"] for r in d["results"])),
    ("route lines", ["routes"], lambda d: {"North", "South", "Picton"} <= {r["route"] for r in d["results"]}),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
