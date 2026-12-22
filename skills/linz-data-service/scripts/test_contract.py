#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    from spatial_contract import run_spatial_tests

    run_spatial_tests()
    tests = unittest.TestLoader().discover(str(Path(__file__).resolve().parents[1] / "tests"))
    if not unittest.TextTestRunner(stream=sys.stderr).run(tests).wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
