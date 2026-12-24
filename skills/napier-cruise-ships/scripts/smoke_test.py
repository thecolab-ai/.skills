#!/usr/bin/env python3
"""Check the fixture and read the cruise schedule."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture calls, dates, filters and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert 0 < len(data["results"]) <= data["meta"]["total"]
    assert data["meta"]["partial"] == (len(data["results"]) < data["meta"]["total"])
    assert all(r["vessel"] and r["disembarkation_eta"] and r["etd"] for r in data["results"])
    print("[PASS] live schedule", len(data["results"]), "calls")
