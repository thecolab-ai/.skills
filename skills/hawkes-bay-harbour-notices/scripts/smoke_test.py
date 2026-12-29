#!/usr/bin/env python3
"""Check the public harbour index in one run."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] offline harbour checks")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print("[SKIP] network error", probe.stdout.strip())
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert data["meta"]["total"] == len(data["results"]) and data["meta"]["paging_complete"]
    assert {r["kind"] for r in data["results"]} == {"direction", "news"}
    print("[PASS]", data["meta"]["latest_data"], data["meta"]["total"], "headlines")
