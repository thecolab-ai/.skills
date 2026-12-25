#!/usr/bin/env python3
"""Fixture assertions plus one published DPMC monthly list."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_fixture

check_fixture()
print("[PASS] fixture: monthly table, filters, attachments, partial rows and errors")
probe = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "month",
                        "2026-08", "--json"], capture_output=True, text=True, timeout=45)
if probe.returncode in (4, 5):
    print("[SKIP] network error:", json.loads(probe.stdout)["error"]["message"])
    raise SystemExit(0)
assert probe.returncode == 0, probe.stderr or probe.stdout
data = json.loads(probe.stdout)
assert data["meta"]["paging_complete"]
assert data["meta"]["matches"] == len(data["results"]) > 0
assert any(r["reference"] == "OIA-2026/27-0093" and len(r["files"]) >= 2 for r in data["results"])
print("[PASS] live DPMC response listing and companion files")
