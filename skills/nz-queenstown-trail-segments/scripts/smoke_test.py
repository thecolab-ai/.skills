#!/usr/bin/env python3
"""Fixture tests, then two small live lookups."""
import cli
import test_contract
import testkit

PROBES = [
    ("Kawarau Gorge sections", ["segments", "--trail", "Kawarau Gorge Trail"],
     lambda d: any(r["trail_name"] == "Kawarau Gorge Trail" and r["average_width_m"] and r["length_m"] > 100 for r in d["results"])),
    ("sections near central Queenstown", ["segments", "--lat", "-45.0335", "--lon", "168.6600", "--radius-km", "1", "--limit", "3"],
     lambda d: d["meta"]["matched"] > 0),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
