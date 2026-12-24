#!/usr/bin/env python3
"""Run the CLI audit and offline export checks."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402

if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
    report["checks"].append("complaint_groups")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
