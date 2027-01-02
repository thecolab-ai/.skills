#!/usr/bin/env python3
"""Offline contract: repository rules, saved source samples and failure states."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402

if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    smoke_test.check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
