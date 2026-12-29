#!/usr/bin/env python3
"""Audit the skill and exercise traffic counts without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        warning = exercise_fixtures()["meta"]["warning"]
        assert "14 days" in warning and "180 days" in warning
        result["checks"].append("traffic_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    raise SystemExit(main())
