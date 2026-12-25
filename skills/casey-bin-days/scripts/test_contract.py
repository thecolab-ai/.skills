#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "60 days" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("casey_bin_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
