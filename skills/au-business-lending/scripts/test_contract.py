#!/usr/bin/env python3
"""Offline source and repository checks."""
import json

from smoke_test import ROOT, fixtures
from contract_test import audit_skill

if __name__ == "__main__":
    import cli
    assert cli.plain("Construćtion") == "construction"
    report = audit_skill(ROOT)
    assert "out of date" in fixtures()["meta"]["note"]
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
