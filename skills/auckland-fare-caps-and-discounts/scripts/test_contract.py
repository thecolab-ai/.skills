#!/usr/bin/env python3
"""Offline contract and schedule tests."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill
from smoke_test import fixtures

if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    report["checks"].append("at_fare_rules")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
