#!/usr/bin/env python3
"""Offline fixture check plus one bounded live request."""
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))
import test_contract  # noqa: E402

test_contract.test_members_are_labelled_as_elected()
test_contract.test_lookups()
assert "SWARBRICK, Chlöe" in test_contract.REAL
print("[PASS] fixture elected members, name matching and as-elected label")
run = subprocess.run([sys.executable, str(SKILL / "scripts/cli.py"), "list", "--json"], capture_output=True, text=True, timeout=60)
if run.returncode == 0:
    payload = json.loads(run.stdout)
    assert payload["total"] >= 120 and all(row["party"] and row["record_status"] == "as elected" for row in payload["data"])
    print("[PASS] live 2026 successful-candidates list")
elif run.returncode in {4, 5}:
    print(f"[SKIP] Electoral Commission results site blocked/unavailable: {run.stderr.strip()[:200]}")
else:
    print(run.stderr, file=sys.stderr)
    raise SystemExit(1)
