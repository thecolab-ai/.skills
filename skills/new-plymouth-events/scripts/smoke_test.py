#!/usr/bin/env python3
"""Check the fixture and read the public event calendar."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture events, dates, paging and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=100, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total_listed"] > 0
    assert all(r["title"] and r["date"] and r["event_url"] for r in data["results"])
    print("[PASS] live calendar", len(data["results"]), "events", data["meta"]["pages"], "pages")
