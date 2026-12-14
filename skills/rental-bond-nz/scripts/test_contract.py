#!/usr/bin/env python3
"""Deterministic repository contract test for this skill.

Also runs the offline fetch regressions in tests/test_fetch_regressions.py,
which patch urllib only so the real nzfetch challenge checks are exercised.
"""
import runpy
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def main() -> int:
    code = run_contract_test(SKILL_DIR)
    regressions = runpy.run_path(str(SKILL_DIR / "tests" / "test_fetch_regressions.py"))
    return code or regressions["run"]()


if __name__ == "__main__":
    raise SystemExit(main())
