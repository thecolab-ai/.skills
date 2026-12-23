#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import sys
from pathlib import Path

from smoke_test import fixture_checks

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill

if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    report["checks"].append("rss_snapshot")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
