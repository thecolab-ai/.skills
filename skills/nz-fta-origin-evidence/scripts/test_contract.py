#!/usr/bin/env python3
"""Deterministic contract test: command surface, declared hosts and saved source replies."""
from harness import contract
from smoke_test import check_offline

if __name__ == "__main__":
    raise SystemExit(contract(check_offline))
