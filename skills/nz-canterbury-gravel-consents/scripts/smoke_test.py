#!/usr/bin/env python3
"""Fixture tests, then two small live lookups."""
import cli
import test_contract
import testkit

PROBES = [
    ("active Waimakariri sites", ["consents", "--river", "Waimakariri", "--status", "active", "--limit", "5"],
     lambda d: d["meta"]["latest_data"] >= "2026-12-21" and d["results"] and all(r["consent_status"] == "Issued - Active" for r in d["results"])),
    ("near Culverden", ["consents", "--lat", "-42.77", "--lon", "172.85", "--radius-km", "15", "--limit", "3"],
     lambda d: d["results"] and all("Hurunui District" in r["districts"] for r in d["results"])),
]

if __name__ == "__main__":
    raise SystemExit(testkit.smoke(test_contract, cli.main, PROBES))
