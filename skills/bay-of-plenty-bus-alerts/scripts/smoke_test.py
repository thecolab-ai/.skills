#!/usr/bin/env python3
"""Check offline cases and one full Baybus alert snapshot."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture route matching, periods, stale data and failures")
probe = subprocess.run([sys.executable, cli.__file__, "alerts", "--period", "all", "--json"],
                       timeout=85, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total_alerts"] > 0
    assert all(r["periods"] and r["routes"] and r["headline"] for r in data["results"])
    print("[PASS] live Baybus notices", len(data["results"]), data["meta"]["latest_data"])
