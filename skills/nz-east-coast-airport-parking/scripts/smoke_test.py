#!/usr/bin/env python3
"""Check both airport pages, one request each."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture bands, cap and error checks")
for airport, total in (("napier", 10), ("gisborne", 8)):
    probe = subprocess.run([sys.executable, cli.__file__, airport, "--json"],
                           timeout=55, text=True, capture_output=True)
    if probe.returncode in (4, 5):
        print(f"[SKIP] {airport} network error: {probe.stdout.strip()}")
        continue
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] == total
    assert data["meta"]["conditions"] and data["meta"]["currency"] == "NZD"
    print("[PASS] live", airport, total, "rows", data["results"][0], data["results"][-1])
