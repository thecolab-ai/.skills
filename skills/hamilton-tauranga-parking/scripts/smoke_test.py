#!/usr/bin/env python3
"""Check Hamilton and Tauranga pages, one request each."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture fees, exceptions and error checks")
for command in ("hamilton", "tauranga"):
    probe = subprocess.run([sys.executable, cli.__file__, command, "--json"],
                           timeout=55, text=True, capture_output=True)
    if probe.returncode in (4, 5):
        print(f"[SKIP] {command} network error: {probe.stdout.strip()}")
        break
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] > 0
    assert data["meta"]["paging_complete"]
    print("[PASS]", command, data["meta"]["total"], "sections")
