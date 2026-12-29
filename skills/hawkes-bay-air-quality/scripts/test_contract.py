#!/usr/bin/env python3
"""Check repository contracts and run the offline air quality fixtures."""
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("station joins, readings and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
