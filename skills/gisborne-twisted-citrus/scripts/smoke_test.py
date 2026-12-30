#!/usr/bin/env python3
"""Check the fixture and read one public season guide page."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture pack prices, dates, search and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert data["results"] and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total_varieties"]
    if data["meta"]["partial"]:
        print("Skipped cards", data["meta"]["skipped"])
    assert all(r["name"] and r["season_label"] and r["product_url"] for r in data["results"])
    print("[PASS] live season guide", len(data["results"]), "varieties")
