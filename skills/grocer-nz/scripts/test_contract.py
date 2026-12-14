#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import os
import stat
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def test_entry_scripts_executable() -> None:
    scripts_dir = SKILL / "scripts"
    for name in ("cli.py", "smoke_test.py", "test_contract.py"):
        script = scripts_dir / name
        mode = stat.S_IMODE(script.stat().st_mode)
        assert os.access(script, os.X_OK) and (mode & stat.S_IXUSR), (
            f"{name} must be executable (0755), got {oct(mode)}"
        )


if __name__ == "__main__":
    test_entry_scripts_executable()
    raise SystemExit(run_contract_test(SKILL))
