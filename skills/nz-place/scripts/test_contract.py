#!/usr/bin/env python3
"""Deterministic repository contract and offline tests for this skill."""
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    tests = unittest.TestLoader().discover(str(SKILL_DIR / "tests"))
    if not unittest.TextTestRunner(stream=sys.stderr).run(tests).wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
