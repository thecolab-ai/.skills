#!/usr/bin/env python3
"""Check the fixture and read the bridge register."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture weights, spacing, filters and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert all(r["road"] and r["bridge"] for r in data["results"])
    print("[PASS] live register", len(data["results"]), "rows", data["meta"]["latest_data"])
