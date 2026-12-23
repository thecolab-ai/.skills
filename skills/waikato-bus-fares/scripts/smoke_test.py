#!/usr/bin/env python3
"""Check examples offline and fetch the council page once."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture fare rows, zones, transfer terms and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] == 10
    assert data["meta"]["transfer_rule"] and data["meta"]["cap_rule"]
    print("[PASS] live cash and Bee Card fares", [(r["zones_travelled"], r["cash"], r["weekly_cap_adult"]) for r in data["results"]])
