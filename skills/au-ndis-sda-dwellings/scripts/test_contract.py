#!/usr/bin/env python3
"""Run the repository audit and offline SDA fixtures."""
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
