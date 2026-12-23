#!/usr/bin/env python3
"""Offline CLI contract and overflow notice tests."""
from pathlib import Path

from smoke_test import check_fixtures
from contract_test import run_contract_test

if __name__ == "__main__":
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
