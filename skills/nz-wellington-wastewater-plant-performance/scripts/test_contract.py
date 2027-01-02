#!/usr/bin/env python3
"""Offline tests: the command-line contract and the parser against stored fixtures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from smoke_test import check_fixtures  # noqa: E402

if __name__ == "__main__":
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
