#!/usr/bin/env python3
"""Deterministic repository contract test, then the offline tests, for this skill."""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    contract = run_contract_test(Path(__file__).resolve().parents[1])
    offline = subprocess.run([sys.executable, str(Path(__file__).with_name("test_offline.py")), "-q"], check=False).returncode
    raise SystemExit(contract or offline)
