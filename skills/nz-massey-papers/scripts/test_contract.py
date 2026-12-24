#!/usr/bin/env python3
"""Check repository contracts and run the offline Massey fixtures."""
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("paper dates, campus and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
