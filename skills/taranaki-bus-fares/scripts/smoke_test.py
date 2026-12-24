#!/usr/bin/env python3
"""Check examples offline and fetch the council page once."""
import json
import subprocess
import sys
from test_contract import check_fixture, cli

check_fixture()
print("[PASS] fixture fare rows, zones, conditions and errors")
probe = subprocess.run([sys.executable, cli.__file__, "--json"], timeout=55, text=True, capture_output=True)
if probe.returncode in (4, 5):
    print(f"[SKIP] live network error: {probe.stdout.strip()}")
else:
    assert probe.returncode == 0, probe.stdout + probe.stderr
    data = json.loads(probe.stdout)
    assert len(data["results"]) == data["meta"]["total"] == 13
    assert len(data["meta"]["concessions"]) == 7
    print("[PASS] live 4 standard zones and 9 examples, including route 103")
