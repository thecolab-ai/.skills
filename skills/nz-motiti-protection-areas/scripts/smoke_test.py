#!/usr/bin/env python3
"""Fixture tests, then two small live lookups."""
import cli
import test_contract
import testkit

PROBES = [
    ("Schooner Rocks reference points", ["--area", "Schooner Rocks"],
     lambda d: d["results"][0]["area_id"] == "MPA2" and len(d["results"][0]["reference_points"]) >= 3),
    ("place at Astrolabe Reef", ["--lat", "-37.54", "--lon", "176.42"],
     lambda d: [k["area_id"] for k in d["results"]] == ["MPA1"]),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
