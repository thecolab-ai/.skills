#!/usr/bin/env python3
"""Deterministic repository contract test for this skill, plus the offline parser/CLI suite."""
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS.parents[2]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SCRIPTS))

from contract_test import run_contract_test  # noqa: E402


def run_offline_suite() -> bool:
    """Run test_finance.py and test_results_2026.py (fixtures and regressions) with output on stderr, keeping stdout JSON-only."""
    suite = unittest.defaultTestLoader.loadTestsFromNames(["test_finance", "test_results_2026"])
    return unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite).wasSuccessful()


if __name__ == "__main__":
    suite_ok = run_offline_suite()
    contract_code = run_contract_test(SCRIPTS.parent)
    raise SystemExit(contract_code or (0 if suite_ok else 1))
