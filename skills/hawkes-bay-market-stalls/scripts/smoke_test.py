#!/usr/bin/env python3
"""Check farmers market pages, one request each."""
import json
import subprocess
import sys
import time
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture markets, tags and error checks")
for command in ("hastings", "napier"):
    if command == "napier":
        time.sleep(3)
    probe = subprocess.run([sys.executable, cli.__file__, command, "--json"],
                           timeout=55, text=True, capture_output=True)
    if probe.returncode in (4, 5):
        print(f"[SKIP] {command} network error: {probe.stdout.strip()}")
        break
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert data["meta"]["paging_complete"]
    print("[PASS] live", command, data["meta"]["total"], "rows")
