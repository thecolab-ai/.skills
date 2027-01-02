#!/usr/bin/env python3
"""Deterministic contract test: repository audit plus offline parser checks."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import fixtures  # noqa: E402

if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    report["checks"].append("checklist_fixture")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["ok"] else 1)
