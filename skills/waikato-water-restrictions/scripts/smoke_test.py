#!/usr/bin/env python3
"""Offline assertions followed by one bounded map request."""
from test_contract import check_fixture, cli
import json
import subprocess
import sys

check_fixture()
print("[PASS] fixture town levels, guidance, freshness and error handling")
probe = subprocess.run([sys.executable, cli.__file__, "alerts", "--json"],
                       timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    payload = json.loads(probe.stdout)
    assert payload["meta"]["total_places"] and payload["meta"]["latest_data"]
    assert all(r["restrictions"] and r["permitted_activities"] for r in payload["results"])
    print("[PASS] live dated map and guidance", payload["meta"]["latest_data"])
